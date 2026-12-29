"""Aviso por cada venta (mail al admin + confirmación al comprador) con SMTP simulado."""

import asyncio
import os
import sys
import unittest
from email import message_from_string
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("MONGO_URI", "mongodb://127.0.0.1:27017/?connectTimeoutMS=100&serverSelectionTimeoutMS=100")
os.environ.setdefault("MONGO_DB_NAME", "rapel_test_unit")
os.environ.setdefault("JWT_SECRET", "backend-tests-only-jwt-secret")
os.environ.setdefault("MERCADOPAGO_ACCESS_TOKEN", "TEST-0000000000000000")
os.environ.setdefault("MERCADOPAGO_WEBHOOK_SECRET", "backend-tests-only-webhook-secret")

from bson import ObjectId

from services import aviso_venta_service, email_service
from tests.memoria_db import BaseMemoria, Coleccion


SMTP_OK = {
    "SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": "587", "SMTP_USER": "rapeltandil@gmail.com",
    "SMTP_PASSWORD": "clave-de-aplicacion", "SMTP_FROM": "rapeltandil@gmail.com",
    "FRONTEND_PUBLIC_URL": "https://tienda.test", "AVISO_VENTAS_EMAIL": "ventas@test.com",
}


def _db(estado_pago="APROBADO", **extra):
    pedido = {
        "_id": ObjectId(), "cliente_email": "comprador@test.com", "estado": "PAGADO",
        "estado_pago": estado_pago, "tipo_entrega": "ENVIO", "direccion_envio": "Rodríguez 123, Tandil",
        "items": [
            {"codigo": "FIL-01", "nombre": "Filtro de aceite <Mann>", "cantidad": 2, "precio_unitario": 1500.5, "subtotal": 3001.0},
            {"codigo": "GAD-S2", "nombre": "Grasa Gadus", "cantidad": 1, "precio_unitario": 9999.0, "subtotal": 9999.0,
             "combo": {"nombre": "Combo taller"}},
        ],
        "subtotal": 13000.0, "costo_envio": 2000.0, "total": 15000.0, "medio_pago": "MERCADOPAGO",
        **extra,
    }
    db = BaseMemoria(
        pedidos=Coleccion([pedido]),
        clientes=Coleccion([{"email": "comprador@test.com", "nombre": "Juan", "apellido": "Pérez", "telefono": "2494 123456"}]),
    )
    return db, str(pedido["_id"])


class SmtpFalso:
    """Reemplaza smtplib.SMTP y guarda lo enviado."""

    def __init__(self, falla=False):
        self.enviados = []
        self.falla = falla

    def __call__(self, host, puerto, timeout=None):
        servidor = MagicMock()
        servidor.__enter__.return_value = servidor
        servidor.__exit__.return_value = False
        if self.falla:
            servidor.login.side_effect = OSError("SMTP caído")
        servidor.send_message.side_effect = lambda m: self.enviados.append(m)
        return servidor

    def cuerpos(self, indice):
        mensaje = message_from_string(self.enviados[indice].as_string())
        partes = {p.get_content_type(): p.get_payload(decode=True).decode("utf-8") for p in mensaje.walk()
                  if not p.is_multipart()}
        return self.enviados[indice], partes


class AvisoVentaServicioTests(unittest.TestCase):
    def test_envia_admin_y_comprador_con_resumen_y_marca_pedido(self):
        db, pedido_id = _db()
        smtp = SmtpFalso()
        with patch.dict(os.environ, SMTP_OK), patch.object(email_service.smtplib, "SMTP", smtp):
            self.assertTrue(aviso_venta_service.enviar_aviso_venta(db, pedido_id))

        self.assertEqual(len(smtp.enviados), 2)
        admin, partes = smtp.cuerpos(0)
        self.assertEqual(admin["To"], "ventas@test.com")
        self.assertIn(pedido_id, admin["Subject"])
        texto, html = partes["text/plain"], partes["text/html"]
        for dato in ["Juan Pérez", "comprador@test.com", "2494 123456", "Rodríguez 123, Tandil",
                     "FIL-01", "GAD-S2", "Combo taller", "$ 1.500,50", "$ 15.000,00",
                     f"https://tienda.test/admin/pedidos?pedido={pedido_id}"]:
            self.assertIn(dato, texto)
        self.assertIn("#28499a", html)
        self.assertIn("R.A.P.E.L", html)
        self.assertIn("&lt;Mann&gt;", html)  # se escapa el HTML de los nombres

        comprador, partes = smtp.cuerpos(1)
        self.assertEqual(comprador["To"], "comprador@test.com")
        self.assertIn("Gracias por tu compra", comprador["Subject"])
        self.assertIn("¡Hola Juan!", partes["text/plain"])
        self.assertIn("$ 15.000,00", partes["text/plain"])
        self.assertNotIn("admin/pedidos", partes["text/plain"])

        pedido = db.pedidos.find_one({})
        self.assertTrue(pedido["aviso_venta_enviado"])
        self.assertEqual(pedido["aviso_venta_detalle"], {"admin": True, "cliente": True})

    def test_no_manda_dos_veces(self):
        db, pedido_id = _db()
        smtp = SmtpFalso()
        with patch.dict(os.environ, SMTP_OK), patch.object(email_service.smtplib, "SMTP", smtp):
            self.assertTrue(aviso_venta_service.enviar_aviso_venta(db, pedido_id))
            self.assertFalse(aviso_venta_service.enviar_aviso_venta(db, pedido_id))
        self.assertEqual(len(smtp.enviados), 2)

    def test_destino_admin_por_defecto_es_smtp_from(self):
        db, pedido_id = _db()
        smtp = SmtpFalso()
        entorno = dict(SMTP_OK, AVISO_VENTAS_EMAIL="")
        with patch.dict(os.environ, entorno), patch.object(email_service.smtplib, "SMTP", smtp):
            aviso_venta_service.enviar_aviso_venta(db, pedido_id)
        self.assertEqual(smtp.enviados[0]["To"], "rapeltandil@gmail.com")

    def test_sin_smtp_no_envia_ni_rompe(self):
        db, pedido_id = _db()
        smtp = SmtpFalso()
        with patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_FROM": ""}), \
                patch.object(email_service.smtplib, "SMTP", smtp):
            self.assertFalse(aviso_venta_service.enviar_aviso_venta(db, pedido_id))
        self.assertEqual(smtp.enviados, [])
        self.assertNotIn("aviso_venta_enviado", db.pedidos.find_one({}))

    def test_smtp_falla_libera_la_marca_para_reintentar(self):
        db, pedido_id = _db()
        with patch.dict(os.environ, SMTP_OK), patch.object(email_service.smtplib, "SMTP", SmtpFalso(falla=True)):
            self.assertFalse(aviso_venta_service.enviar_aviso_venta(db, pedido_id))
        self.assertFalse(db.pedidos.find_one({}).get("aviso_venta_enviado"))
        smtp = SmtpFalso()
        with patch.dict(os.environ, SMTP_OK), patch.object(email_service.smtplib, "SMTP", smtp):
            self.assertTrue(aviso_venta_service.enviar_aviso_venta(db, pedido_id))
        self.assertEqual(len(smtp.enviados), 2)

    def test_pedido_no_aprobado_no_avisa(self):
        db, pedido_id = _db(estado_pago="PENDIENTE")
        smtp = SmtpFalso()
        with patch.dict(os.environ, SMTP_OK), patch.object(email_service.smtplib, "SMTP", smtp):
            self.assertFalse(aviso_venta_service.enviar_aviso_venta(db, pedido_id))
        self.assertEqual(smtp.enviados, [])

    def test_retiro_en_local_y_errores_inesperados(self):
        db, pedido_id = _db(tipo_entrega="RETIRO", direccion_envio=None)
        smtp = SmtpFalso()
        with patch.dict(os.environ, SMTP_OK), patch.object(email_service.smtplib, "SMTP", smtp):
            aviso_venta_service.enviar_aviso_venta(db, pedido_id)
            self.assertFalse(aviso_venta_service.enviar_aviso_venta(db, "id-invalido"))
        self.assertIn("Retiro en el local", smtp.cuerpos(0)[1]["text/plain"])


class AvisoVentaRutasTests(unittest.TestCase):
    def _webhook(self, db, pedido_id, smtp):
        import routes.webhook as webhook_routes
        from tests.test_backend import make_request, make_signature

        def marcar(pid):
            db.pedidos.update_one({"_id": ObjectId(pid)}, {"$set": {"estado": "PAGADO", "estado_pago": "APROBADO"}})
            return True

        request = make_request(
            "POST", "/webhook/?type=payment&data.id=pay-9", {"data": {"id": "pay-9"}},
            {"x-signature": make_signature("pay-9", "req-9"), "x-request-id": "req-9"},
        )
        with patch.dict(os.environ, SMTP_OK), patch.object(email_service.smtplib, "SMTP", smtp), \
                patch.object(webhook_routes, "db", db), \
                patch.object(webhook_routes, "WEBHOOK_SECRET", os.environ["MERCADOPAGO_WEBHOOK_SECRET"]), \
                patch.object(webhook_routes, "obtener_pago", return_value={"status": 200, "response": {
                    "status": "approved", "transaction_amount": 15000.0, "external_reference": pedido_id}}), \
                patch.object(webhook_routes, "marcar_pagado", side_effect=marcar), \
                patch.object(webhook_routes, "registrar_pago"), \
                patch.object(webhook_routes, "crear_factura", return_value={"numero": 1}):
            return asyncio.run(webhook_routes.recibir_webhook(request))

    def test_webhook_aprobado_repetido_avisa_una_sola_vez(self):
        db, pedido_id = _db(estado_pago="PENDIENTE", estado="PENDIENTE")
        smtp = SmtpFalso()
        self.assertTrue(self._webhook(db, pedido_id, smtp)["ok"])
        self.assertTrue(self._webhook(db, pedido_id, smtp)["ok"])
        self.assertEqual(len(smtp.enviados), 2)
        self.assertTrue(db.pedidos.find_one({})["aviso_venta_enviado"])

    def test_webhook_sigue_ok_si_smtp_falla(self):
        db, pedido_id = _db(estado_pago="PENDIENTE", estado="PENDIENTE")
        resultado = self._webhook(db, pedido_id, SmtpFalso(falla=True))
        self.assertTrue(resultado["ok"])
        self.assertEqual(db.pedidos.find_one({})["estado_pago"], "APROBADO")

    def test_pago_manual_desde_admin_avisa(self):
        import routes.admin as admin_routes
        db, pedido_id = _db(estado_pago="PENDIENTE", estado="PENDIENTE")
        smtp = SmtpFalso()
        with patch.dict(os.environ, SMTP_OK), patch.object(email_service.smtplib, "SMTP", smtp), \
                patch.object(admin_routes, "db", db), \
                patch.object(admin_routes, "crear_factura", return_value={"numero": 7}), \
                patch.object(admin_routes.auditoria_service, "registrar"):
            admin_routes.registrar_pago_manual(pedido_id, admin_routes.RegistrarPago(
                medio="TRANSFERENCIA", nota="Transferencia recibida"), {"email": "admin@test.com"})
            admin_routes.registrar_pago_manual(pedido_id, admin_routes.RegistrarPago(
                medio="TRANSFERENCIA", nota="Transferencia recibida"), {"email": "admin@test.com"})
        self.assertEqual(len(smtp.enviados), 2)
        self.assertEqual([m["To"] for m in smtp.enviados], ["ventas@test.com", "comprador@test.com"])


if __name__ == "__main__":
    unittest.main()
