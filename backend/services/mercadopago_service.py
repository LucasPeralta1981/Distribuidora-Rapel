import hashlib
import hmac
import os

from dotenv import load_dotenv

import mercadopago

load_dotenv()

ACCESS_TOKEN = os.getenv(
    "MERCADOPAGO_ACCESS_TOKEN"
)

FRONTEND_PUBLIC_URL = os.getenv(
    "FRONTEND_PUBLIC_URL",
    "http://localhost:3000"
).rstrip(
    "/"
)

BACKEND_PUBLIC_URL = os.getenv(
    "BACKEND_PUBLIC_URL",
    ""
).rstrip(
    "/"
)

WEBHOOK_SECRET = os.getenv("MERCADOPAGO_WEBHOOK_SECRET", "")

_sdk = None


def _get_sdk():
    """Crea el SDK recién cuando se usa, para que la app arranque sin Mercado Pago configurado."""
    global _sdk
    if _sdk is None:
        if not ACCESS_TOKEN:
            raise RuntimeError("MERCADOPAGO_ACCESS_TOKEN no está configurado.")
        _sdk = mercadopago.SDK(ACCESS_TOKEN)
    return _sdk


def crear_preferencia(
    titulo: str,
    precio: float
):

    if not BACKEND_PUBLIC_URL:

        raise RuntimeError(
            "BACKEND_PUBLIC_URL no está configurada. "
            "Debe ser la URL pública del backend que recibe /webhook/."
        )

    if os.getenv("VERCEL_ENV") == "production" and not FRONTEND_PUBLIC_URL.startswith("https://"):
        raise RuntimeError(
            "FRONTEND_PUBLIC_URL debe ser la URL HTTPS pública del sitio en producción."
        )

    if os.getenv("VERCEL_ENV") == "production" and not BACKEND_PUBLIC_URL.startswith("https://"):
        raise RuntimeError(
            "BACKEND_PUBLIC_URL debe ser la URL HTTPS pública del backend en producción."
        )

    pedido_id = titulo.replace(
        "Pedido RAPEL ",
        ""
    ).strip()

    url_resultado = (
        f"{FRONTEND_PUBLIC_URL}"
        f"/pago/resultado?pedido_id={pedido_id}"
    )

    preference_data = {

        "items": [

            {
                "title": titulo,
                "quantity": 1,
                "unit_price": float(precio)
            }

        ],

        "external_reference": pedido_id,

        "notification_url": (
            f"{BACKEND_PUBLIC_URL}"
            "/webhook/"
        ),

        "back_urls": {
            "success": url_resultado,
            "pending": url_resultado,
            "failure": url_resultado
        },

        "auto_return": "approved"

    }

    respuesta = _get_sdk().preference().create(
        preference_data
    )

    return {

        "preference_id":
        respuesta["response"]["id"],

        "checkout_url":
        respuesta["response"]["init_point"]

    }


def obtener_pago(
    payment_id
):

    respuesta = _get_sdk().payment().get(
        payment_id
    )

    return respuesta


def validar_firma_webhook(
    signature: str | None,
    request_id: str | None,
    data_id: str | None
):

    if not WEBHOOK_SECRET or not signature:
        return False

    values = {}
    for component in signature.split(","):
        key, separator, value = component.strip().partition("=")
        if separator:
            values[key] = value

    timestamp = values.get("ts")
    received_hash = values.get("v1")
    if not timestamp or not received_hash:
        return False

    manifest = ""
    if data_id:
        manifest += f"id:{data_id.lower()};"
    if request_id:
        manifest += f"request-id:{request_id};"
    manifest += f"ts:{timestamp};"

    expected_hash = hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        manifest.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(expected_hash, received_hash)
