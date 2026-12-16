"""Prueba optativa contra MongoDB de staging y Mercado Pago sandbox.

No importar la aplicación antes de validar el entorno: database.mongodb crea
su cliente de Mongo al importarse.
"""

import asyncio
import hashlib
import hmac
import json
import os
import re
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from unittest.mock import patch

from dotenv import load_dotenv


# Carga solo el archivo local de staging. No se leen las credenciales generales
# de .env ni se sobreescriben variables que ya estén definidas en el proceso.
load_dotenv(Path(__file__).with_name(".env.staging"), override=False)


def setUpModule():
    global app, db, mongo_client, mercadopago_service, webhook_routes
    global backend_url, webhook_secret

    if os.getenv("RUN_STAGING_INTEGRATION") != "1":
        raise unittest.SkipTest(
            "Integración de staging omitida: configura el entorno de prueba y "
            "RUN_STAGING_INTEGRATION=1 para habilitarla explícitamente."
        )

    required = (
        "MONGO_TEST_URI",
        "MONGO_TEST_DB_NAME",
        "MERCADOPAGO_SANDBOX_ACCESS_TOKEN",
        "MERCADOPAGO_WEBHOOK_SECRET",
        "BACKEND_PUBLIC_URL",
        "FRONTEND_TEST_URL",
        "STAGING_CONFIRMATION",
    )
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            "Faltan variables de staging: " + ", ".join(missing)
        )

    mongo_uri = os.environ["MONGO_TEST_URI"]
    db_name = os.environ["MONGO_TEST_DB_NAME"]
    access_token = os.environ["MERCADOPAGO_SANDBOX_ACCESS_TOKEN"]
    backend_url = os.environ["BACKEND_PUBLIC_URL"].rstrip("/")
    frontend_url = os.environ["FRONTEND_TEST_URL"].rstrip("/")
    webhook_secret = os.environ["MERCADOPAGO_WEBHOOK_SECRET"]

    if os.environ["STAGING_CONFIRMATION"] != "I_CONFIRM_THIS_IS_STAGING":
        raise RuntimeError(
            "STAGING_CONFIRMATION debe ser I_CONFIRM_THIS_IS_STAGING."
        )

    if not mongo_uri.startswith(("mongodb://", "mongodb+srv://")):
        raise RuntimeError("MONGO_TEST_URI debe ser una URI MongoDB válida.")
    if not re.fullmatch(r"rapel_test_[a-z0-9_]+", db_name):
        raise RuntimeError(
            "MONGO_TEST_DB_NAME debe comenzar con rapel_test_ para evitar "
            "escribir en la base de producción."
        )
    if not access_token.startswith("TEST-"):
        raise RuntimeError(
            "MERCADOPAGO_SANDBOX_ACCESS_TOKEN no tiene el prefijo sandbox TEST-."
        )
    for name, url in (("BACKEND_PUBLIC_URL", backend_url), ("FRONTEND_TEST_URL", frontend_url)):
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise RuntimeError(f"{name} debe ser una URL HTTPS pública válida.")

    # Sobrescribir cualquier valor cargado desde .env: esta suite solo usa
    # las variables explícitas de prueba indicadas arriba.
    os.environ["MONGO_URI"] = mongo_uri
    os.environ["MONGO_DB_NAME"] = db_name
    os.environ["MERCADOPAGO_ACCESS_TOKEN"] = access_token
    os.environ["BACKEND_PUBLIC_URL"] = backend_url
    os.environ["FRONTEND_PUBLIC_URL"] = frontend_url
    os.environ["JWT_SECRET"] = "staging-integration-test-only-secret"

    from database.mongodb import client, db as test_db
    import main
    import routes.webhook as loaded_webhook_routes
    import services.mercadopago_service as loaded_mercadopago_service

    mongo_client = client
    db = test_db
    app = main.app
    webhook_routes = loaded_webhook_routes
    mercadopago_service = loaded_mercadopago_service

    # Fail before any writes if this explicit test cluster is unreachable.
    mongo_client.admin.command("ping")


def tearDownModule():
    client = globals().get("mongo_client")
    if client is not None:
        client.close()


def signed_headers(payment_id, request_id):
    timestamp = str(int(time.time()))
    manifest = (
        f"id:{payment_id.lower()};request-id:{request_id};ts:{timestamp};"
    )
    digest = hmac.new(
        webhook_secret.encode("utf-8"),
        manifest.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return {
        "x-signature": f"ts={timestamp},v1={digest}",
        "x-request-id": request_id,
    }


def asgi_post(path, payload, headers):
    body = json.dumps(payload).encode("utf-8")
    parsed = urlsplit(path)
    header_items = [
        (b"host", b"staging-test"),
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    header_items.extend((key.lower().encode(), value.encode()) for key, value in headers.items())
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": parsed.path,
        "raw_path": parsed.path.encode(),
        "query_string": parsed.query.encode(),
        "root_path": "",
        "headers": header_items,
        "client": ("127.0.0.1", 12345),
        "server": ("staging-test", 443),
    }
    sent = []
    delivered = False

    async def receive():
        nonlocal delivered
        if not delivered:
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    async def invoke():
        await app(scope, receive, send)

    asyncio.run(invoke())
    status = next(item["status"] for item in sent if item["type"] == "http.response.start")
    response_body = b"".join(
        item.get("body", b"") for item in sent if item["type"] == "http.response.body"
    )
    return status, response_body


class StagingIntegrationTests(unittest.TestCase):
    def test_public_staging_mongo_sandbox_preference_and_invoice_flow(self):
        import requests
        from bson import ObjectId

        # Confirma que la URL que Mercado Pago recibirá apunta a la API publicada.
        response = requests.get(f"{backend_url}/", timeout=20)
        self.assertEqual(response.status_code, 200)
        self.assertIn("API RAPEL funcionando", response.text)

        order_id = ObjectId()
        payment_id = f"staging-{int(time.time())}-{order_id}"
        request_id = f"staging-request-{order_id}"
        order = {
            "_id": order_id,
            "cliente_email": "staging-buyer@example.test",
            "estado": "PENDIENTE",
            "estado_pago": "PENDIENTE",
            "items": [],
            "subtotal": 100.0,
            "descuento": 0.0,
            "iva": 21.0,
            "total": 121.0,
        }
        db.pedidos.insert_one(order)
        self.addCleanup(db.pedidos.delete_one, {"_id": order_id})
        self.addCleanup(db.pagos.delete_many, {"pedido_id": str(order_id)})
        self.addCleanup(db.facturas.delete_many, {"pedido_id": str(order_id)})

        # Esta llamada crea una preferencia real en la cuenta sandbox.
        preference = mercadopago_service.crear_preferencia(
            f"Pedido RAPEL {order_id}", order["total"]
        )
        self.assertTrue(preference["preference_id"])
        self.assertTrue(preference["checkout_url"].startswith("https://"))

        preference_result = mercadopago_service._get_sdk().preference().get(
            preference["preference_id"]
        )
        preference_data = preference_result.get("response", {})
        self.assertEqual(preference_data.get("external_reference"), str(order_id))
        self.assertEqual(
            preference_data.get("notification_url"), f"{backend_url}/webhook/"
        )

        # La ruta procesa una notificación firmada contra Mongo real de staging.
        # obtener_pago se simula para no inventar un pago que no existe en MP.
        notification_path = "/webhook/?" + urlencode({
            "type": "payment", "data.id": payment_id,
        })
        with patch.object(webhook_routes, "obtener_pago", return_value={
            "status": 200,
            "response": {
                "status": "approved",
                "transaction_amount": order["total"],
                "external_reference": str(order_id),
            },
        }):
            status, body = asgi_post(
                notification_path,
                {"data": {"id": payment_id}},
                signed_headers(payment_id, request_id),
            )
        self.assertEqual(status, 200, body.decode("utf-8", errors="replace"))
        self.assertTrue(json.loads(body)["ok"])

        saved_order = db.pedidos.find_one({"_id": order_id})
        self.assertEqual(saved_order["estado_pago"], "APROBADO")
        self.assertEqual(db.pagos.count_documents({"payment_id": payment_id}), 1)
        invoice = db.facturas.find_one({"pedido_id": str(order_id)})
        self.assertIsNotNone(invoice)
        self.assertEqual(invoice["estado"], "EMITIDA")

