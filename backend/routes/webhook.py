import logging

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from bson import ObjectId

from database.mongodb import db

from services.mercadopago_service import (
    obtener_pago,
    validar_firma_webhook,
    WEBHOOK_SECRET
)

from services.pedido_service import (
    marcar_pagado,
    marcar_rechazado,
    devolver_stock_pedido
)

from services.pago_service import (
    registrar_pago
)

from services.factura_service import (
    crear_factura
)

from services import seguridad_service
from services import aviso_venta_service

ESTADOS_PENDIENTES_MP = {"pending", "in_process", "authorized", "in_mediation"}


router = APIRouter(
    prefix="/webhook",
    tags=["Webhook"]
)


@router.post("/")
async def recibir_webhook(
    request: Request
):
    try:
        data = await request.json()
    except Exception:
        data = {}

    if not isinstance(data, dict):
        data = {}

    payment_data = data.get("data")
    if not isinstance(payment_data, dict):
        payment_data = {}

    topic = (
        data.get("type")
        or request.query_params.get("type")
        or request.query_params.get("topic")
    )

    if topic and topic not in {"payment", "payments"}:
        return {"ok": True, "ignorado": True}

    # Mercado Pago incluye data.id como parámetro y ese mismo valor forma
    # parte de la firma; usarlo como fuente canónica evita desajustes con el body.
    signed_data_id = request.query_params.get("data.id")
    payment_id = signed_data_id

    if not payment_id:
        raise HTTPException(
            status_code=400,
            detail="La notificación no incluye el parámetro firmado data.id"
        )

    body_data_id = payment_data.get("id")
    if body_data_id and str(body_data_id).lower() != payment_id.lower():
        raise HTTPException(
            status_code=400,
            detail="El ID del pago del body no coincide con el ID firmado"
        )

    if not WEBHOOK_SECRET:
        raise HTTPException(
            status_code=503,
            detail="Falta configurar MERCADOPAGO_WEBHOOK_SECRET"
        )

    if not validar_firma_webhook(
        request.headers.get("x-signature"),
        request.headers.get("x-request-id"),
        signed_data_id
    ):
        raise HTTPException(
            status_code=401,
            detail="Firma de Mercado Pago inválida"
        )

    try:
        pago = obtener_pago(payment_id)

        http_status = pago.get("status") if pago else None
        if not pago or (isinstance(http_status, int) and http_status >= 400):
            raise RuntimeError("No se pudo consultar el pago en Mercado Pago")

        detalle = pago.get("response", {})
        if not detalle:
            raise RuntimeError("Mercado Pago devolvió una respuesta vacía")

        status = detalle.get("status")
        monto = detalle.get("transaction_amount", 0)

        # La preferencia envía el ID en external_reference. description queda
        # como respaldo para pagos creados antes de este cambio.
        pedido_id = detalle.get("external_reference")
        if not pedido_id:
            descripcion = detalle.get("description", "")
            pedido_id = descripcion.replace("Pedido RAPEL ", "", 1).strip()

        if not pedido_id:
            raise ValueError("El pago no contiene una referencia de pedido")

        pedido_object_id = ObjectId(str(pedido_id))
        pedido = db.pedidos.find_one({"_id": pedido_object_id})
        if not pedido:
            raise ValueError("No se encontró el pedido asociado al pago")

        monto_pedido = pedido.get("total", 0)
        moneda = detalle.get("currency_id")
        if status == "approved" and (
            round(float(monto), 2) != round(float(monto_pedido), 2)
            or (moneda and moneda != "ARS")
        ):
            # Se marca para revisión (control interno) y se reintenta: nunca
            # se aprueba un pedido con un monto distinto al total.
            seguridad_service.marcar_revision(
                db, pedido_id,
                [f"Pago aprobado de Mercado Pago por {monto} {moneda or ''} distinto del total {monto_pedido}".strip()]
            )
            raise ValueError("El monto aprobado no coincide con el total del pedido")

        cliente_email = pedido.get("cliente_email", "")
        pago_existente = db.pagos.find_one({"payment_id": str(payment_id)})
        if (
            pago_existente
            and pago_existente.get("pedido_id") != str(pedido_id)
        ):
            raise ValueError("El pago ya está asociado a otro pedido")

        if status == "approved" and (
            pedido.get("estado") in {"CANCELADO", "RECHAZADO"}
            or pedido.get("stock_devuelto") is True
        ):
            # Pago aprobado sobre un pedido cancelado/rechazado: se registra el
            # dinero, pero el pedido NO se reactiva solo; queda para revisión.
            registrar_pago(
                pedido_id=pedido_id,
                cliente_email=cliente_email,
                payment_id=payment_id,
                monto=monto,
                estado="APROBADO"
            )
            seguridad_service.marcar_revision(
                db, pedido_id,
                ["Pago aprobado sobre un pedido cancelado o rechazado: revisar stock o devolver el dinero"]
            )
            return {"ok": True, "mensaje": "Pago registrado; el pedido quedó para revisión"}

        if status == "approved":
            if not marcar_pagado(pedido_id):
                raise RuntimeError("No se pudo marcar el pedido como pagado")

            registrar_pago(
                pedido_id=pedido_id,
                cliente_email=cliente_email,
                payment_id=payment_id,
                monto=monto,
                estado="APROBADO"
            )

            # Aviso de la venta (admin + comprador). Idempotente y sin lanzar:
            # un webhook repetido no lo vuelve a mandar y un fallo de SMTP no
            # frena el pago.
            await run_in_threadpool(aviso_venta_service.enviar_aviso_venta, db, pedido_id)

            # Aunque el pago ya exista, se reintenta la factura: el intento
            # anterior pudo haber fallado después de guardar el pago.
            factura = crear_factura(pedido_id)
            if not factura:
                raise RuntimeError("No se pudo crear la factura del pedido")

            return {"ok": True, "mensaje": "Pago y factura procesados"}

        if status == "rejected":
            if pago_existente:
                return {"ok": True, "mensaje": "Pago rechazado ya procesado"}

            if not marcar_rechazado(pedido_id):
                return {
                    "ok": True,
                    "mensaje": "Se ignoró el rechazo porque el pedido ya está aprobado"
                }

            devolver_stock_pedido(pedido_id)
            registrar_pago(
                pedido_id=pedido_id,
                cliente_email=cliente_email,
                payment_id=payment_id,
                monto=monto,
                estado="RECHAZADO"
            )

            return {"ok": True, "mensaje": "Pago rechazado procesado"}

        if status in ESTADOS_PENDIENTES_MP:
            # Idempotente: registra/actualiza el pago en PENDIENTE sin pisar un
            # pago ya aprobado o rechazado del mismo payment_id.
            if not pago_existente or pago_existente.get("estado") == "PENDIENTE":
                registrar_pago(
                    pedido_id=pedido_id,
                    cliente_email=cliente_email,
                    payment_id=payment_id,
                    monto=monto,
                    estado="PENDIENTE"
                )
            return {"ok": True, "mensaje": "Pago pendiente registrado"}

        return {"ok": True, "mensaje": f"Estado sin acción: {status}"}

    except Exception as error:
        logging.exception("Error procesando notificación de Mercado Pago")
        raise HTTPException(
            status_code=500,
            detail="No se pudo procesar la notificación de pago"
        ) from error
