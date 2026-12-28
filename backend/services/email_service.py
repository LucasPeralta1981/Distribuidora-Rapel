import smtplib

from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


def enviar_pedido_email(
    destino,
    asunto,
    contenido
):

    remitente = "TU_CORREO@gmail.com"

    password = "TU_PASSWORD"

    mensaje = MIMEMultipart()

    mensaje["From"] = remitente

    mensaje["To"] = destino

    mensaje["Subject"] = asunto

    mensaje.attach(
        MIMEText(
            contenido,
            "plain"
        )
    )

    servidor = smtplib.SMTP(
        "smtp.gmail.com",
        587
    )

    servidor.starttls()

    servidor.login(
        remitente,
        password
    )

    servidor.send_message(
        mensaje
    )

    servidor.quit()

    return True
    

# ==========================================
# ENVÍO GENÉRICO POR SMTP (configurable)
# ==========================================
#
# Variables: SMTP_HOST, SMTP_PORT (587 por defecto; 465 usa SSL),
# SMTP_USER, SMTP_PASSWORD y SMTP_FROM. Si faltan SMTP_HOST o SMTP_FROM
# no se envía nada: se registra un aviso y se devuelve False.

import logging
import os

_logger = logging.getLogger(__name__)


def smtp_configurado():
    return bool(os.getenv("SMTP_HOST", "").strip() and os.getenv("SMTP_FROM", "").strip())


def enviar_email(destino, asunto, texto, html=None):
    if not smtp_configurado():
        _logger.warning("SMTP no configurado: no se envió el email '%s'.", asunto)
        return False

    host = os.getenv("SMTP_HOST", "").strip()
    try:
        puerto = int(os.getenv("SMTP_PORT", "587") or 587)
    except ValueError:
        puerto = 587
    usuario = os.getenv("SMTP_USER", "").strip()
    clave = os.getenv("SMTP_PASSWORD", "")
    remitente = os.getenv("SMTP_FROM", "").strip()

    mensaje = MIMEMultipart("alternative")
    mensaje["From"] = remitente
    mensaje["To"] = destino
    mensaje["Subject"] = asunto
    mensaje.attach(MIMEText(texto, "plain", "utf-8"))
    if html:
        mensaje.attach(MIMEText(html, "html", "utf-8"))

    try:
        if puerto == 465:
            servidor = smtplib.SMTP_SSL(host, puerto, timeout=15)
        else:
            servidor = smtplib.SMTP(host, puerto, timeout=15)
            servidor.starttls()
        with servidor:
            if usuario:
                servidor.login(usuario, clave)
            servidor.send_message(mensaje)
        return True
    except Exception:
        # Nunca se registra el contenido (puede tener un enlace de un solo uso).
        _logger.exception("No se pudo enviar el email '%s' por SMTP.", asunto)
        return False
