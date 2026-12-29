from fastapi import APIRouter, Depends
from fastapi import HTTPException

from bson import ObjectId

from database.mongodb import db

from services.mercadopago_service import (
    crear_preferencia,
    mp_configurado
)
from services import auditoria_service, aviso_venta_service, seguridad_service

from services.pago_service import (
    listar_pagos,
    pagos_por_pedido,
    pagos_por_cliente,
    registrar_pago
)

from services.pedido_service import (
    marcar_pagado
)

from services.factura_service import (
    crear_factura
)
from services.security_service import (
    obtener_usuario_actual,
    verificar_admin,
    verificar_propietario_o_admin
)


# ==========================================
# ROUTER
# ==========================================

router = APIRouter(
    prefix="/pagos",
    tags=["Pagos"]
)


# ==========================================
# HISTORIAL DE PAGOS
# ==========================================

@router.get("/historial", dependencies=[Depends(verificar_admin)])
def historial_pagos():

    return listar_pagos()


# ==========================================
# PAGOS POR PEDIDO
# ==========================================

@router.get("/pedido/{pedido_id}")
def obtener_pagos_pedido(
    pedido_id: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    try:
        object_id = ObjectId(pedido_id)
    except Exception:
        raise HTTPException(status_code=400, detail="ID de pedido inválido")

    pedido = db.pedidos.find_one({"_id": object_id})
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    verificar_propietario_o_admin(
        pedido.get("cliente_email", ""),
        usuario
    )

    return pagos_por_pedido(
        pedido_id
    )


# ==========================================
# PAGOS POR CLIENTE
# ==========================================

@router.get("/cliente/{email}")
def obtener_pagos_cliente(
    email: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    return pagos_por_cliente(
        email
    )


# ==========================================
# GENERAR LINK DE PAGO MERCADO PAGO
# ==========================================

@router.post(
    "/crear-link/{pedido_id}"
)
def crear_link_pago(
    pedido_id: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    # --------------------------------------
    # VALIDAR ID
    # --------------------------------------

    try:

        pedido = db.pedidos.find_one(
            {
                "_id":
                ObjectId(
                    pedido_id
                )
            }
        )

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="ID de pedido inválido"
        )

    # --------------------------------------
    # VALIDAR PEDIDO
    # --------------------------------------

    if not pedido:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    verificar_propietario_o_admin(
        pedido.get("cliente_email", ""),
        usuario
    )

    if pedido.get("estado_pago") == "APROBADO":
        raise HTTPException(
            status_code=409,
            detail="El pedido ya está pagado"
        )

    if pedido.get("estado") in {"CANCELADO", "RECHAZADO"}:
        raise HTTPException(
            status_code=409,
            detail="No se puede cobrar un pedido cancelado o rechazado"
        )

    if not mp_configurado():
        raise HTTPException(
            status_code=503,
            detail="Mercado Pago no está disponible en este momento. Elegí otro medio de pago."
        )

    if pedido.get("medio_pago") == "CUENTA_CORRIENTE":
        raise HTTPException(
            status_code=409,
            detail="Este pedido está cargado a cuenta corriente."
        )

    try:
        total_pedido = round(float(pedido.get("total") or 0), 2)
    except (TypeError, ValueError):
        total_pedido = 0
    if total_pedido <= 0:
        raise HTTPException(status_code=409, detail="El pedido no tiene un total válido para cobrar.")

    # Etapa 4: verificación de email antes del primer pago online alto
    # (solo cuentas nuevas y solo si está configurado el monto y el email).
    cliente = db.clientes.find_one({"email": pedido.get("cliente_email", "")})
    if seguridad_service.requiere_verificacion_email(
        db, cliente if isinstance(cliente, dict) else None, total_pedido
    ):
        try:
            from routes.seguridad import enviar_verificacion, preparar_verificacion
            enlace = preparar_verificacion(pedido.get("cliente_email", ""))
            if enlace:
                enviar_verificacion(pedido.get("cliente_email", ""), enlace)
        except Exception:
            pass
        raise HTTPException(
            status_code=403,
            detail={
                "codigo": "EMAIL_NO_VERIFICADO",
                "mensaje": (
                    "Antes de tu primer pago online por este monto necesitamos verificar tu email. "
                    "Te enviamos un enlace: abrilo y volvé a intentar. También podés elegir otro medio de pago."
                ),
            }
        )

    # --------------------------------------
    # CREAR PREFERENCIA MERCADO PAGO
    # --------------------------------------

    try:
        pago = crear_preferencia(
            f"Pedido RAPEL {pedido_id}",
            total_pedido,
            payer_email=pedido.get("cliente_email") or None,
            pedido_id=pedido_id
        )
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="No se pudo iniciar el pago con Mercado Pago. Probá de nuevo en unos minutos."
        ) from error

    # --------------------------------------
    # GUARDAR DATOS DE MERCADO PAGO
    # --------------------------------------

    db.pedidos.update_one(

        {
            "_id":
            ObjectId(
                pedido_id
            )
        },

        {
            "$set": {

                "preference_id":
                pago["preference_id"],

                "checkout_url":
                pago["checkout_url"],

                "estado_pago":
                "PENDIENTE"
            }
        }
    )

    # --------------------------------------
    # RESPUESTA
    # --------------------------------------

    return {

        "pedido_id":
        pedido_id,

        "total":
        pedido["total"],

        "preference_id":
        pago["preference_id"],

        "checkout_url":
        pago["checkout_url"],

        "estado_pago":
        "PENDIENTE"
    }


# ==========================================
# REGISTRAR PAGO MANUAL
# ==========================================

@router.post(
    "/manual"
)
def registrar_pago_manual(

    pedido_id: str,

    monto: float,

    medio_pago: str,

    referencia: str,

    cliente_email: str | None = None,
    motivo: str | None = None,
    usuario_admin: dict = Depends(verificar_admin)
):

    # Etapa 4: marcar un pago exige motivo (queda en Auditoría como acción sensible).
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise HTTPException(
            status_code=400,
            detail="Indicá el motivo del pago manual (mínimo 5 caracteres)."
        )

    # --------------------------------------
    # VALIDAR ID DEL PEDIDO
    # --------------------------------------

    try:

        pedido = db.pedidos.find_one(
            {
                "_id":
                ObjectId(
                    pedido_id
                )
            }
        )

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="ID de pedido inválido"
        )

    # --------------------------------------
    # PEDIDO NO ENCONTRADO
    # --------------------------------------

    if not pedido:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    # --------------------------------------
    # VERIFICAR SI YA ESTÁ PAGADO
    # --------------------------------------

    if pedido.get(
        "estado_pago"
    ) == "APROBADO":

        raise HTTPException(
            status_code=400,
            detail="El pedido ya tiene un pago aprobado"
        )

    if pedido.get("estado") in {"CANCELADO", "RECHAZADO"}:
        raise HTTPException(
            status_code=409,
            detail="No se puede registrar un pago para un pedido cancelado"
        )

    # --------------------------------------
    # OBTENER TOTAL DEL PEDIDO
    # --------------------------------------

    total_pedido = float(
        pedido.get(
            "total",
            0
        )
    )

    # --------------------------------------
    # CONVERTIR MONTO
    # --------------------------------------

    monto_pago = float(
        monto
    )

    # --------------------------------------
    # VALIDAR MONTO
    # --------------------------------------

    monto_pago = round(monto_pago, 2)
    total_pedido = round(total_pedido, 2)

    if monto_pago != total_pedido:

        raise HTTPException(

            status_code=400,

            detail=(
                "El monto del pago "
                f"({monto_pago}) "
                "no coincide con el total "
                f"del pedido ({total_pedido})"
            )
        )

    # --------------------------------------
    # OBTENER EMAIL DEL PEDIDO
    # --------------------------------------

    email_pedido = pedido.get("cliente_email")
    if cliente_email and email_pedido and cliente_email.lower() != email_pedido.lower():
        raise HTTPException(
            status_code=400,
            detail="El email no coincide con el pedido"
        )
    cliente_email = email_pedido

    # --------------------------------------
    # VALIDAR EMAIL
    # --------------------------------------

    if not cliente_email:

        raise HTTPException(
            status_code=400,
            detail="El pedido no tiene cliente_email"
        )

    # --------------------------------------
    # VALIDAR REFERENCIA
    # --------------------------------------

    if not referencia:

        raise HTTPException(
            status_code=400,
            detail="La referencia del pago es obligatoria"
        )

    pago_existente = db.pagos.find_one({"payment_id": referencia})
    if (
        pago_existente
        and pago_existente.get("pedido_id") != pedido_id
    ):
        raise HTTPException(
            status_code=409,
            detail="La referencia ya está asociada a otro pedido"
        )

    # --------------------------------------
    # REGISTRAR PAGO
    # --------------------------------------
    #
    # IMPORTANTE:
    #
    # El pago_service actual utiliza:
    #
    # payment_id
    #
    # Por eso usamos la referencia manual
    # como identificador del pago.
    #
    # Ejemplo:
    #
    # MANUAL-0001
    #
    # --------------------------------------

    pago = registrar_pago(

        pedido_id=pedido_id,

        cliente_email=cliente_email,

        payment_id=referencia,

        monto=monto_pago,

        estado="APROBADO",

        medio_pago=medio_pago
    )

    # --------------------------------------
    # MARCAR PEDIDO COMO PAGADO
    # --------------------------------------

    marcado = marcar_pagado(
        pedido_id
    )

    # --------------------------------------
    # VERIFICAR ACTUALIZACIÓN
    # --------------------------------------

    if not marcado:

        raise HTTPException(

            status_code=500,

            detail=(
                "El pago fue registrado "
                "pero no se pudo marcar "
                "el pedido como pagado"
            )
        )

    auditoria_service.registrar(
        db, usuario_admin, "pago", "pago_manual", pedido_id,
        {"estado_pago": pedido.get("estado_pago"), "total": pedido.get("total")},
        {"estado_pago": "APROBADO", "total": pedido.get("total"), "medio": medio_pago,
         "referencia": referencia},
        motivo=motivo, sensible=True,
    )

    # Aviso de la venta (admin + comprador); nunca rompe el registro del pago.
    aviso_venta_service.enviar_aviso_venta(db, pedido_id)

    factura = crear_factura(pedido_id)

    if not factura:
        raise HTTPException(
            status_code=500,
            detail=(
                "El pago quedó registrado y el pedido pagado, "
                "pero no se pudo generar la factura"
            )
        )

    # --------------------------------------
    # RESPUESTA
    # --------------------------------------

    return {

        "ok":
        True,

        "mensaje":
        "Pago registrado correctamente",

        "pedido_id":
        pedido_id,

        "monto":
        monto_pago,

        "medio_pago":
        medio_pago,

        "referencia":
        referencia,

        "estado_pago":
        "APROBADO",

        "estado_pedido":
        "PAGADO",

        "pago_id":
        str(
            pago["_id"]
        ),

        "factura_numero":
        factura["numero"]
    }
