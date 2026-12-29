"""Aviso por cada venta: mail al admin y confirmación al comprador.

Se llama cuando un pedido pasa a pago APROBADO (webhook de Mercado Pago o
pago registrado a mano desde el admin). Es idempotente: antes de enviar se
marca el pedido con ``aviso_venta_enviado`` de forma atómica, así un webhook
repetido no manda dos veces. Nunca lanza excepciones: si SMTP no está
configurado o falla, se registra en el log y el pago sigue su curso.

Variables:
- AVISO_VENTAS_EMAIL: destinatario del aviso al admin (por defecto SMTP_FROM).
  Acepta varias direcciones separadas por coma.
- FRONTEND_PUBLIC_URL: base del enlace al pedido en el admin.
- SMTP_*: ver services/email_service.py.
"""

import logging
import os
from datetime import datetime, timezone
from html import escape
from urllib.parse import quote

from bson import ObjectId

from services import email_service

_logger = logging.getLogger(__name__)

AZUL = "#28499a"
MARCA = "R.A.P.E.L"
RUTA_ADMIN_PEDIDOS = "/admin/pedidos"


# ------------------------------------------
# Formato
# ------------------------------------------

def _numero(valor) -> float:
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


def formato_pesos(valor) -> str:
    texto = f"{_numero(valor):,.2f}"  # 1,234.56
    texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"$ {texto}"


def destinatarios_admin() -> list[str]:
    crudo = os.getenv("AVISO_VENTAS_EMAIL", "").strip() or os.getenv("SMTP_FROM", "").strip()
    return [d.strip() for d in crudo.split(",") if d.strip()]


def enlace_admin(pedido_id: str) -> str:
    base = os.getenv("FRONTEND_PUBLIC_URL", "http://localhost:3000").strip().rstrip("/")
    # admin-hoy: abre la ficha del pedido en el panel (antes la lista con ?pedido=).
    return f"{base}{RUTA_ADMIN_PEDIDOS}/{quote(str(pedido_id))}"


def _datos_cliente(db, pedido: dict) -> dict:
    email = str(pedido.get("cliente_email") or "").strip()
    cliente = None
    if email:
        try:
            cliente = db.clientes.find_one({"email": email})
        except Exception:
            cliente = None
    if not isinstance(cliente, dict):
        cliente = {}
    nombre = " ".join(
        p for p in [str(cliente.get("nombre") or "").strip(), str(cliente.get("apellido") or "").strip()] if p
    ) or str(pedido.get("nombre_facturacion") or "").strip()
    telefono = str(cliente.get("telefono") or pedido.get("telefono") or "").strip()
    return {"nombre": nombre, "email": email, "telefono": telefono}


def _entrega(pedido: dict) -> str:
    if str(pedido.get("tipo_entrega") or "").upper() == "ENVIO":
        direccion = str(pedido.get("direccion_envio") or "").strip()
        return f"Envío a domicilio: {direccion}" if direccion else "Envío a domicilio"
    return "Retiro en el local"


def _renglones(pedido: dict) -> list[dict]:
    filas = []
    for item in pedido.get("items") or []:
        if not isinstance(item, dict):
            continue
        cantidad = item.get("cantidad", 0)
        precio = _numero(item.get("precio_unitario", item.get("precio")))
        subtotal = item.get("subtotal")
        subtotal = _numero(subtotal) if subtotal is not None else precio * _numero(cantidad)
        nombre = str(item.get("nombre") or item.get("codigo") or "")
        combo = item.get("combo")
        if isinstance(combo, dict) and combo.get("nombre"):
            nombre = f"{nombre} (combo: {combo['nombre']})"
        filas.append({
            "codigo": str(item.get("codigo") or ""),
            "nombre": nombre,
            "cantidad": cantidad,
            "precio": precio,
            "subtotal": subtotal,
        })
    return filas


def _totales(pedido: dict) -> list[tuple[str, float]]:
    lineas = []
    if _numero(pedido.get("subtotal")):
        lineas.append(("Subtotal", _numero(pedido.get("subtotal"))))
    if _numero(pedido.get("descuento")):
        lineas.append(("Descuento", -_numero(pedido.get("descuento"))))
    if _numero(pedido.get("costo_envio")):
        lineas.append(("Envío", _numero(pedido.get("costo_envio"))))
    return lineas


# ------------------------------------------
# Armado de los mails
# ------------------------------------------

def _tabla_texto(filas) -> str:
    return "\n".join(
        f"- [{f['codigo']}] {f['nombre']} x {f['cantidad']} — {formato_pesos(f['precio'])} c/u = {formato_pesos(f['subtotal'])}"
        for f in filas
    ) or "- (sin renglones)"


def _tabla_html(filas, pedido) -> str:
    celda = "padding:6px 8px;border-bottom:1px solid #e5e7eb;"
    filas_html = "".join(
        f"<tr><td style='{celda}font-family:monospace'>{escape(f['codigo'])}</td>"
        f"<td style='{celda}'>{escape(f['nombre'])}</td>"
        f"<td style='{celda}text-align:center'>{escape(str(f['cantidad']))}</td>"
        f"<td style='{celda}text-align:right'>{formato_pesos(f['precio'])}</td>"
        f"<td style='{celda}text-align:right'>{formato_pesos(f['subtotal'])}</td></tr>"
        for f in filas
    )
    extra = "".join(
        f"<tr><td colspan='4' style='padding:4px 8px;text-align:right'>{escape(nombre)}</td>"
        f"<td style='padding:4px 8px;text-align:right'>{formato_pesos(valor)}</td></tr>"
        for nombre, valor in _totales(pedido)
    )
    total = (
        f"<tr><td colspan='4' style='padding:8px;text-align:right;font-weight:bold'>Total</td>"
        f"<td style='padding:8px;text-align:right;font-weight:bold;color:{AZUL}'>{formato_pesos(pedido.get('total'))}</td></tr>"
    )
    encabezado = "".join(
        f"<th style='padding:6px 8px;text-align:{al};background:{AZUL};color:#fff'>{t}</th>"
        for t, al in [("Código", "left"), ("Producto", "left"), ("Cant.", "center"),
                      ("Precio", "right"), ("Subtotal", "right")]
    )
    return (
        "<table style='border-collapse:collapse;width:100%;font-size:14px'>"
        f"<thead><tr>{encabezado}</tr></thead><tbody>{filas_html}{extra}{total}</tbody></table>"
    )


def _envoltorio_html(titulo: str, cuerpo: str) -> str:
    return (
        "<!DOCTYPE html><html lang='es'><body style='margin:0;padding:0;background:#f3f4f6'>"
        "<div style='max-width:640px;margin:0 auto;font-family:Arial,Helvetica,sans-serif;color:#111827'>"
        f"<div style='background:{AZUL};color:#fff;padding:18px 24px'>"
        f"<div style='font-size:24px;font-weight:bold;letter-spacing:2px'>{MARCA}</div>"
        f"<div style='font-size:15px;margin-top:4px'>{escape(titulo)}</div></div>"
        f"<div style='background:#fff;padding:20px 24px'>{cuerpo}</div>"
        f"<div style='padding:12px 24px;font-size:12px;color:#6b7280'>{MARCA} · Tandil</div>"
        "</div></body></html>"
    )


def armar_mail_admin(pedido: dict, cliente: dict) -> tuple[str, str, str]:
    pedido_id = str(pedido.get("_id"))
    filas = _renglones(pedido)
    entrega = _entrega(pedido)
    medio = str(pedido.get("medio_pago") or "").replace("_", " ").title()
    enlace = enlace_admin(pedido_id)
    asunto = f"Nueva venta {formato_pesos(pedido.get('total'))} - Pedido #{pedido_id} - {MARCA}"

    texto = "\n".join([
        f"¡Entró una venta! El pedido #{pedido_id} tiene el pago aprobado.",
        "",
        "Cliente:",
        f"  Nombre: {cliente['nombre'] or '-'}",
        f"  Email: {cliente['email'] or '-'}",
        f"  Teléfono: {cliente['telefono'] or '-'}",
        "",
        f"Entrega: {entrega}",
        f"Medio de pago: {medio or '-'}",
        "",
        "Renglones:",
        _tabla_texto(filas),
        "",
        *[f"{n}: {formato_pesos(v)}" for n, v in _totales(pedido)],
        f"TOTAL: {formato_pesos(pedido.get('total'))}",
        "",
        f"Ver el pedido en el admin: {enlace}",
    ])

    datos = "".join(
        f"<tr><td style='padding:3px 12px 3px 0;color:#6b7280'>{etiqueta}</td><td>{escape(valor or '-')}</td></tr>"
        for etiqueta, valor in [("Cliente", cliente["nombre"]), ("Email", cliente["email"]),
                                ("Teléfono", cliente["telefono"]), ("Entrega", entrega),
                                ("Medio de pago", medio)]
    )
    cuerpo = (
        f"<p style='font-size:16px'>¡Entró una venta! El pedido <b>#{escape(pedido_id)}</b> tiene el pago aprobado.</p>"
        f"<table style='font-size:14px;margin-bottom:16px'>{datos}</table>"
        f"{_tabla_html(filas, pedido)}"
        f"<p style='margin-top:20px'><a href='{escape(enlace, quote=True)}' "
        f"style='background:{AZUL};color:#fff;padding:10px 18px;border-radius:6px;text-decoration:none;display:inline-block'>"
        "Ver el pedido en el admin</a></p>"
    )
    return asunto, texto, _envoltorio_html("Nueva venta", cuerpo)


def armar_mail_comprador(pedido: dict, cliente: dict) -> tuple[str, str, str]:
    pedido_id = str(pedido.get("_id"))
    filas = _renglones(pedido)
    entrega = _entrega(pedido)
    nombre = (cliente["nombre"] or "").split(" ")[0]
    saludo = f"¡Hola {nombre}!" if nombre else "¡Hola!"
    asunto = f"¡Gracias por tu compra! Pedido #{pedido_id} - {MARCA}"
    siguiente = (
        "Te vamos a avisar cuando lo despachemos."
        if str(pedido.get("tipo_entrega") or "").upper() == "ENVIO"
        else "Te avisamos cuando esté listo para que pases a retirarlo."
    )

    texto = "\n".join([
        saludo,
        "",
        f"Recibimos el pago de tu pedido #{pedido_id}. ¡Gracias por comprar en {MARCA}!",
        "",
        "Resumen de tu compra:",
        _tabla_texto(filas),
        "",
        *[f"{n}: {formato_pesos(v)}" for n, v in _totales(pedido)],
        f"TOTAL: {formato_pesos(pedido.get('total'))}",
        "",
        f"Entrega: {entrega}",
        siguiente,
        "",
        "Cualquier consulta, respondé este mail.",
        f"El equipo de {MARCA}",
    ])
    cuerpo = (
        f"<p style='font-size:16px'>{escape(saludo)}</p>"
        f"<p>Recibimos el pago de tu pedido <b>#{escape(pedido_id)}</b>. ¡Gracias por comprar en {MARCA}!</p>"
        f"{_tabla_html(filas, pedido)}"
        f"<p style='margin-top:16px'><b>Entrega:</b> {escape(entrega)}<br>{escape(siguiente)}</p>"
        f"<p>Cualquier consulta, respondé este mail.<br>El equipo de {MARCA}</p>"
    )
    return asunto, texto, _envoltorio_html("Confirmación de compra", cuerpo)


# ------------------------------------------
# Envío idempotente
# ------------------------------------------

def _reservar(db, object_id):
    """Marca el pedido como avisado sólo si estaba aprobado y sin aviso.

    Devuelve el pedido si esta llamada ganó la marca; None si otra ya avisó.
    """
    filtro = {"_id": object_id, "estado_pago": "APROBADO", "aviso_venta_enviado": {"$ne": True}}
    marca = {"$set": {"aviso_venta_enviado": True, "aviso_venta_fecha": datetime.now(timezone.utc)}}
    resultado = db.pedidos.update_one(filtro, marca)
    if getattr(resultado, "modified_count", 0) != 1:
        return None
    pedido = db.pedidos.find_one({"_id": object_id})
    return pedido if isinstance(pedido, dict) else None


def enviar_aviso_venta(db, pedido_id) -> bool:
    """Envía los dos mails de la venta. Devuelve True si salió al menos uno.

    Nunca lanza excepciones.
    """
    try:
        if not email_service.smtp_configurado():
            _logger.warning("SMTP no configurado: no se envió el aviso de la venta %s.", pedido_id)
            return False
        object_id = ObjectId(str(pedido_id))
        pedido = _reservar(db, object_id)
        if not pedido:
            return False

        cliente = _datos_cliente(db, pedido)
        enviados = {"admin": False, "cliente": False}

        admins = destinatarios_admin()
        if admins:
            asunto, texto, html = armar_mail_admin(pedido, cliente)
            enviados["admin"] = bool(email_service.enviar_email(", ".join(admins), asunto, texto, html))
        else:
            _logger.warning("Sin AVISO_VENTAS_EMAIL ni SMTP_FROM: no se avisó al admin del pedido %s.", pedido_id)

        if cliente["email"]:
            asunto, texto, html = armar_mail_comprador(pedido, cliente)
            enviados["cliente"] = bool(email_service.enviar_email(cliente["email"], asunto, texto, html))

        if not any(enviados.values()):
            # No salió nada: se libera la marca para que un próximo aviso
            # (webhook repetido) lo vuelva a intentar.
            db.pedidos.update_one({"_id": object_id},
                                  {"$set": {"aviso_venta_enviado": False},
                                   "$unset": {"aviso_venta_fecha": ""}})
            _logger.warning("No se pudo enviar el aviso de la venta %s.", pedido_id)
            return False

        db.pedidos.update_one({"_id": object_id}, {"$set": {"aviso_venta_detalle": enviados}})
        return True
    except Exception:
        _logger.exception("Error enviando el aviso de la venta %s.", pedido_id)
        return False
