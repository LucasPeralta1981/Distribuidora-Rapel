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
    