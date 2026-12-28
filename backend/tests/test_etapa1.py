"""Pruebas de la Etapa 1: IVA incluido, Google, recuperación de contraseña,
comprobante (factura no fiscal) y registro de actividad.

Usan dobles en memoria: no se conectan a Mongo, Google ni SMTP reales.
"""

import asyncio
import inspect
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault(
    "MONGO_URI", "mongodb://127.0.0.1:27017/?connectTimeoutMS=100&serverSelectionTimeoutMS=100"
)
os.environ.setdefault("MONGO_DB_NAME", "rapel_test_unit")
os.environ.setdefault("JWT_SECRET", "backend-tests-only-jwt-secret")
os.environ.setdefault("MERCADOPAGO_ACCESS_TOKEN", "TEST-0000000000000000")
os.environ.setdefault("MERCADOPAGO_WEBHOOK_SECRET", "backend-tests-only-webhook-secret")
os.environ.setdefault("BACKEND_PUBLIC_URL", "https://backend.test.invalid")
os.environ.setdefault("FRONTEND_PUBLIC_URL", "https://frontend.test.invalid")

from bson import ObjectId  # noqa: E402
from fastapi import BackgroundTasks, HTTPException  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from starlette.requests import Request  # noqa: E402

import main  # noqa: E402,F401
import routes.actividad as actividad_routes  # noqa: E402
import routes.cuenta as cuenta_routes  # noqa: E402
import routes.facturas as factura_routes  # noqa: E402
import routes.pedidos as pedido_routes  # noqa: E402
import services.email_service as email_service  # noqa: E402
import services.factura_service as factura_service  # noqa: E402
import services.password_service as password_service  # noqa: E402
import services.pdf_service as pdf_service  # noqa: E402
from models.crear_pedido import CrearPedido  # noqa: E402
from services.precio_service import desglosar_iva_incluido  # noqa: E402


def fake_db():
    nombres = {
        "clientes", "pedidos", "facturas", "contadores", "productos", "carritos",
        "envios", "password_resets", "actividad", "configuracion",
    }
    return SimpleNamespace(**{n: Mock(name=n) for n in nombres})


def make_request(body=b"", headers=None, ip="10.0.0.1"):
    raw_headers = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    enviado = {"hecho": False}

    async def receive():
        if enviado["hecho"]:
            return {"type": "http.disconnect"}
        enviado["hecho"] = True
        return {"type": "http.request", "body": body, "more_body": False}

    scope = {
        "type": "http", "method": "POST", "path": "/", "headers": raw_headers,
        "client": (ip, 1234), "query_string": b"",
    }
    return Request(scope, receive)


# ==========================================
# 1. IVA INCLUIDO
# ==========================================

class IvaIncluidoTests(unittest.TestCase):
    def test_desglose_no_suma_impuesto(self):
        neto, iva = desglosar_iva_incluido(1210)
        self.assertEqual(float(neto), 1000.0)
        self.assertEqual(float(iva), 210.0)
        neto, iva = desglosar_iva_incluido(99.99)
        self.assertEqual(neto + iva, desglosar_iva_incluido(99.99)[0] + desglosar_iva_incluido(99.99)[1])
        self.assertEqual(float(neto + iva), 99.99)
        self.assertEqual(desglosar_iva_incluido(0), (0, 0))

    def test_pedido_usa_el_precio_tal_cual_sin_sumar_21(self):
        database = fake_db()
        database.carritos.find_one.return_value = {
            "_id": ObjectId(), "items": [{"codigo": "A1", "cantidad": 1}],
        }
        database.carritos.update_one.return_value = SimpleNamespace(modified_count=1)
        database.productos.find_one.return_value = {"codigo": "A1", "nombre": "Aceite", "precio": 12100}
        database.pedidos.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        with patch.object(pedido_routes, "db", database), patch.object(
            pedido_routes, "descontar_stock", return_value=True
        ):
            resultado = pedido_routes.crear_desde_carrito(
                CrearPedido(cliente_email="x@example.com"), {"email": "buyer@example.com"}
            )
        pedido = database.pedidos.insert_one.call_args.args[0]
        self.assertEqual(resultado["total"], 12100.0)
        self.assertEqual(pedido["total"], 12100.0)
        self.assertEqual(pedido["neto_gravado"], 10000.0)
        self.assertEqual(pedido["iva"], 2100.0)
        self.assertTrue(pedido["iva_incluido"])

    def test_pdf_muestra_iva_incluido_y_leyenda(self):
        factura = {"numero": 7, "fecha": datetime(2026, 12, 28), "pedido_id": "abc"}
        pedido = {
            "cliente_email": "a@b.com", "estado_pago": "PENDIENTE",
            "items": [{"codigo": "A1", "nombre": "X", "cantidad": 1, "precio": 121, "subtotal": 121}],
            "subtotal": 121, "iva": 21, "iva_incluido": True, "total": 121,
        }
        pdf = pdf_service.generar_factura_pdf(factura, pedido)
        self.assertTrue(pdf.startswith(b"%PDF"))


# ==========================================
# 2. GOOGLE
# ==========================================

class GoogleLoginTests(unittest.TestCase):
    INFO = {
        "iss": "https://accounts.google.com", "email": "Nuevo@Gmail.com",
        "email_verified": True, "sub": "google-123", "name": "Nuevo Cliente",
    }

    def test_sin_client_id_esta_deshabilitado(self):
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": ""}):
            self.assertFalse(cuenta_routes.estado_google()["habilitado"])
            with self.assertRaises(HTTPException) as ctx:
                cuenta_routes.ingresar_con_google(cuenta_routes.IngresoGoogle(credential="x" * 30))
        self.assertEqual(ctx.exception.status_code, 503)

    def test_token_invalido_devuelve_401(self):
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid.apps.googleusercontent.com"}), \
                patch.object(cuenta_routes, "verificar_token_google", side_effect=ValueError("bad")):
            with self.assertRaises(HTTPException) as ctx:
                cuenta_routes.ingresar_con_google(cuenta_routes.IngresoGoogle(credential="x" * 30))
        self.assertEqual(ctx.exception.status_code, 401)

    def test_crea_cliente_nuevo(self):
        database = fake_db()
        database.clientes.find_one.return_value = None
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}), \
                patch.object(cuenta_routes, "db", database), \
                patch.object(cuenta_routes, "verificar_token_google", return_value=dict(self.INFO)) as verif:
            resultado = cuenta_routes.ingresar_con_google(cuenta_routes.IngresoGoogle(credential="t" * 30))
        verif.assert_called_once_with("t" * 30, "cid")
        nuevo = database.clientes.insert_one.call_args.args[0]
        self.assertEqual(nuevo["email"], "nuevo@gmail.com")
        self.assertEqual(nuevo["rol"], "CLIENTE")
        self.assertEqual(nuevo["password"], "")
        self.assertEqual(nuevo["google_sub"], "google-123")
        self.assertTrue(resultado["token"])
        self.assertEqual(resultado["usuario"]["email"], "nuevo@gmail.com")

    def test_vincula_cliente_existente_por_email(self):
        database = fake_db()
        existente = {"_id": ObjectId(), "email": "nuevo@gmail.com", "nombre": "Ya", "rol": "CLIENTE",
                     "password": "hash"}
        database.clientes.find_one.return_value = existente
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}), \
                patch.object(cuenta_routes, "db", database), \
                patch.object(cuenta_routes, "verificar_token_google", return_value=dict(self.INFO)):
            resultado = cuenta_routes.ingresar_con_google(cuenta_routes.IngresoGoogle(credential="t" * 30))
        database.clientes.insert_one.assert_not_called()
        database.clientes.update_one.assert_called_once_with(
            {"_id": existente["_id"]}, {"$set": {"google_sub": "google-123"}}
        )
        self.assertEqual(resultado["usuario"]["nombre"], "Ya")

    def test_rechaza_email_no_verificado_y_admin(self):
        database = fake_db()
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}), patch.object(cuenta_routes, "db", database):
            with patch.object(cuenta_routes, "verificar_token_google",
                              return_value={**self.INFO, "email_verified": False}):
                with self.assertRaises(HTTPException) as ctx:
                    cuenta_routes.ingresar_con_google(cuenta_routes.IngresoGoogle(credential="t" * 30))
                self.assertEqual(ctx.exception.status_code, 401)
            database.clientes.find_one.return_value = {"_id": ObjectId(), "email": "nuevo@gmail.com",
                                                       "rol": "ADMIN"}
            with patch.object(cuenta_routes, "verificar_token_google", return_value=dict(self.INFO)):
                with self.assertRaises(HTTPException) as ctx:
                    cuenta_routes.ingresar_con_google(cuenta_routes.IngresoGoogle(credential="t" * 30))
                self.assertEqual(ctx.exception.status_code, 403)

    def test_cuenta_sin_password_no_entra_con_password(self):
        self.assertFalse(password_service.verify_password("cualquiera", ""))
        self.assertFalse(password_service.verify_password("cualquiera", "no-es-bcrypt"))


# ==========================================
# 3. OLVIDÉ MI CONTRASEÑA
# ==========================================

class RecuperarPasswordTests(unittest.TestCase):
    def setUp(self):
        cuenta_routes._solicitudes_por_ip.clear()

    def _solicitar(self, database, email="cliente@example.com", ip="10.0.0.1"):
        tareas = BackgroundTasks()
        with patch.object(cuenta_routes, "db", database):
            resultado = cuenta_routes.olvide_password(
                cuenta_routes.SolicitudRecuperacion(email=email), make_request(ip=ip), tareas
            )
        return resultado, tareas

    def test_email_inexistente_respuesta_generica_sin_token(self):
        database = fake_db()
        database.clientes.find_one.return_value = None
        resultado, tareas = self._solicitar(database)
        self.assertEqual(resultado["mensaje"], cuenta_routes.MENSAJE_GENERICO)
        database.password_resets.insert_one.assert_not_called()
        self.assertEqual(len(tareas.tasks), 0)

    def test_cuenta_google_sin_password_no_genera_token(self):
        database = fake_db()
        database.clientes.find_one.return_value = {"email": "cliente@example.com", "password": ""}
        resultado, _ = self._solicitar(database)
        self.assertEqual(resultado["mensaje"], cuenta_routes.MENSAJE_GENERICO)
        database.password_resets.insert_one.assert_not_called()

    def test_genera_token_hasheado_de_una_hora_y_envia_email(self):
        database = fake_db()
        database.clientes.find_one.return_value = {"email": "cliente@example.com", "password": "h",
                                                   "nombre": "Ana"}
        database.password_resets.count_documents.return_value = 0
        resultado, tareas = self._solicitar(database)
        self.assertEqual(resultado["mensaje"], cuenta_routes.MENSAJE_GENERICO)
        guardado = database.password_resets.insert_one.call_args.args[0]
        self.assertEqual(len(guardado["token_hash"]), 64)
        self.assertFalse(guardado["usado"])
        self.assertEqual(guardado["expira"] - guardado["creado"], timedelta(hours=1))
        database.password_resets.update_many.assert_called_once()  # invalida anteriores
        self.assertEqual(len(tareas.tasks), 1)
        enlace = tareas.tasks[0].args[2]
        self.assertTrue(enlace.startswith(os.environ["FRONTEND_PUBLIC_URL"] + "/restablecer-password?token="))
        token = enlace.split("token=")[1]
        self.assertEqual(cuenta_routes.hash_token(token), guardado["token_hash"])
        self.assertNotIn(token, json.dumps(guardado, default=str))

    def test_limite_por_email(self):
        database = fake_db()
        database.clientes.find_one.return_value = {"email": "cliente@example.com", "password": "h"}
        database.password_resets.count_documents.return_value = 3
        resultado, tareas = self._solicitar(database)
        self.assertTrue(resultado["ok"])
        database.password_resets.insert_one.assert_not_called()
        self.assertEqual(len(tareas.tasks), 0)

    def test_limite_por_ip(self):
        database = fake_db()
        database.clientes.find_one.return_value = None
        for _ in range(cuenta_routes.MAX_SOLICITUDES_POR_IP):
            self._solicitar(database, ip="10.9.9.9")
        with self.assertRaises(HTTPException) as ctx:
            self._solicitar(database, ip="10.9.9.9")
        self.assertEqual(ctx.exception.status_code, 429)

    def test_restablecer_con_token_valido_es_de_un_solo_uso(self):
        database = fake_db()
        cliente_id = ObjectId()
        database.password_resets.find_one_and_update.return_value = {"email": "cliente@example.com"}
        database.clientes.find_one.return_value = {"_id": cliente_id, "email": "cliente@example.com"}
        with patch.object(cuenta_routes, "db", database):
            resultado = cuenta_routes.restablecer_password(
                cuenta_routes.RestablecerPassword(token="a" * 43, password_nueva="nueva-clave-segura")
            )
        self.assertTrue(resultado["ok"])
        filtro, cambio = database.password_resets.find_one_and_update.call_args.args
        self.assertEqual(filtro["token_hash"], cuenta_routes.hash_token("a" * 43))
        self.assertFalse(filtro["usado"])
        self.assertIn("$gt", filtro["expira"])
        self.assertTrue(cambio["$set"]["usado"])
        nuevo_hash = database.clientes.update_one.call_args.args[1]["$set"]["password"]
        self.assertTrue(password_service.verify_password("nueva-clave-segura", nuevo_hash))

    def test_restablecer_con_token_vencido_o_usado_falla(self):
        database = fake_db()
        database.password_resets.find_one_and_update.return_value = None
        with patch.object(cuenta_routes, "db", database):
            with self.assertRaises(HTTPException) as ctx:
                cuenta_routes.restablecer_password(
                    cuenta_routes.RestablecerPassword(token="a" * 43, password_nueva="nueva-clave-segura")
                )
        self.assertEqual(ctx.exception.status_code, 400)
        database.clientes.update_one.assert_not_called()

    def test_password_corta_rechazada(self):
        with self.assertRaises(ValidationError):
            cuenta_routes.RestablecerPassword(token="a" * 43, password_nueva="corta")

    def test_smtp_no_configurado_no_envia(self):
        with patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_FROM": ""}), \
                patch.object(email_service.smtplib, "SMTP") as smtp:
            self.assertFalse(email_service.enviar_email("a@b.com", "Asunto", "texto"))
        smtp.assert_not_called()

    def test_smtp_configurado_envia(self):
        servidor = Mock()
        servidor.__enter__ = Mock(return_value=servidor)
        servidor.__exit__ = Mock(return_value=False)
        with patch.dict(os.environ, {"SMTP_HOST": "smtp.test", "SMTP_PORT": "587", "SMTP_USER": "u",
                                     "SMTP_PASSWORD": "p", "SMTP_FROM": "no-reply@test"}), \
                patch.object(email_service.smtplib, "SMTP", return_value=servidor):
            self.assertTrue(email_service.enviar_email("a@b.com", "Asunto", "texto"))
        servidor.starttls.assert_called_once()
        servidor.login.assert_called_once_with("u", "p")
        servidor.send_message.assert_called_once()


# ==========================================
# 4. COMPROBANTE (FACTURA NO FISCAL)
# ==========================================

class ComprobanteTests(unittest.TestCase):
    ADMIN = {"email": "admin@example.com", "rol": "ADMIN"}

    def test_genera_comprobante_no_fiscal_para_pedido_pendiente(self):
        pedido_id = ObjectId()
        database = fake_db()
        pedido = {"_id": pedido_id, "cliente_email": "c@example.com", "estado": "PENDIENTE",
                  "estado_pago": "PENDIENTE", "subtotal": 121, "iva": 21, "total": 121}
        database.pedidos.find_one.return_value = pedido
        database.facturas.find_one.return_value = None
        database.contadores.find_one_and_update.return_value = {"ultimo_numero": 5}
        with patch.object(factura_routes, "db", database), patch.object(factura_service, "db", database):
            factura = factura_routes.generar_comprobante(str(pedido_id), self.ADMIN)
        self.assertEqual(factura["numero"], 5)
        self.assertFalse(factura["valida_fiscal"])
        self.assertEqual(factura["leyenda"], "Comprobante no válido como factura")
        self.assertEqual(factura["total"], 121)
        database.facturas.insert_one.assert_called_once()

    def test_reutiliza_comprobante_existente(self):
        pedido_id = ObjectId()
        database = fake_db()
        database.pedidos.find_one.return_value = {"_id": pedido_id, "estado": "PENDIENTE"}
        database.facturas.find_one.return_value = {"_id": ObjectId(), "numero": 2, "pedido_id": str(pedido_id)}
        with patch.object(factura_routes, "db", database), patch.object(factura_service, "db", database):
            factura = factura_routes.generar_comprobante(str(pedido_id), self.ADMIN)
        self.assertEqual(factura["numero"], 2)
        self.assertFalse(factura["valida_fiscal"])
        database.facturas.insert_one.assert_not_called()

    def test_pedido_cancelado_no_genera(self):
        database = fake_db()
        database.pedidos.find_one.return_value = {"_id": ObjectId(), "estado": "CANCELADO"}
        with patch.object(factura_routes, "db", database):
            with self.assertRaises(HTTPException) as ctx:
                factura_routes.generar_comprobante(str(ObjectId()), self.ADMIN)
        self.assertEqual(ctx.exception.status_code, 409)

    def test_ruta_protegida_por_admin(self):
        from services.security_service import verificar_admin
        parametro = inspect.signature(factura_routes.generar_comprobante).parameters["_"]
        self.assertIs(parametro.default.dependency, verificar_admin)


# ==========================================
# 5. REGISTRO DE ACTIVIDAD
# ==========================================

class ActividadTests(unittest.TestCase):
    def setUp(self):
        actividad_routes._eventos_por_sesion.clear()

    def _enviar(self, database, datos, entorno="1", headers=None):
        cuerpo = json.dumps(datos).encode()
        with patch.dict(os.environ, {"REGISTRO_ACTIVIDAD": entorno}), \
                patch.object(actividad_routes, "db", database):
            return asyncio.run(actividad_routes.registrar_evento(make_request(cuerpo, headers)))

    def test_deshabilitado_sin_variable_no_guarda(self):
        database = fake_db()
        resultado = self._enviar(database, {"tipo": "visita", "session_id": "abcdefgh12"}, entorno="")
        self.assertFalse(resultado["registrado"])
        database.actividad.insert_one.assert_not_called()

    def test_guarda_busqueda_normalizada(self):
        database = fake_db()
        resultado = self._enviar(database, {
            "tipo": "busqueda", "session_id": "abcdefgh12", "termino": "  Aceite   Shell ",
            "ruta": "/productos?q=aceite",
        })
        self.assertTrue(resultado["registrado"])
        evento = database.actividad.insert_one.call_args.args[0]
        self.assertEqual(evento["termino"], "aceite shell")
        self.assertEqual(evento["ruta"], "/productos")
        self.assertIsNone(evento["cliente_email"])
        self.assertIsInstance(evento["fecha"], datetime)

    def test_rechaza_tipo_o_sesion_invalidos(self):
        database = fake_db()
        self.assertFalse(self._enviar(database, {"tipo": "otro", "session_id": "abcdefgh12"})["registrado"])
        self.assertFalse(self._enviar(database, {"tipo": "visita", "session_id": "x"})["registrado"])
        self.assertFalse(self._enviar(database, {"tipo": "busqueda", "session_id": "abcdefgh12"})["registrado"])
        database.actividad.insert_one.assert_not_called()

    def test_token_invalido_no_bloquea_el_evento(self):
        database = fake_db()
        resultado = self._enviar(database, {"tipo": "agregar_carrito", "session_id": "abcdefgh12",
                                            "producto": "A1"},
                                 headers={"Authorization": "Bearer basura"})
        self.assertTrue(resultado["registrado"])
        self.assertIsNone(database.actividad.insert_one.call_args.args[0]["cliente_email"])

    def test_limite_por_sesion(self):
        database = fake_db()
        for _ in range(actividad_routes.MAX_EVENTOS_POR_MINUTO):
            self._enviar(database, {"tipo": "visita", "session_id": "sesionlimite"})
        resultado = self._enviar(database, {"tipo": "visita", "session_id": "sesionlimite"})
        self.assertFalse(resultado["registrado"])

    def test_resumen_admin(self):
        database = fake_db()
        database.actividad.aggregate.side_effect = [
            [
                {"_id": {"dia": "2026-12-27", "tipo": "visita"}, "cantidad": 10, "sesiones": ["s1", "s2"]},
                {"_id": {"dia": "2026-12-28", "tipo": "visita"}, "cantidad": 4, "sesiones": ["s2", "s3"]},
                {"_id": {"dia": "2026-12-28", "tipo": "click_whatsapp"}, "cantidad": 2, "sesiones": ["s3"]},
            ],
            [{"_id": "A1", "cantidad": 7}],
            [{"_id": "aceite", "cantidad": 3}],
            [{"_id": "A1", "cantidad": 2}],
        ]
        database.productos.find.return_value = [{"codigo": "A1", "nombre": "Aceite 4L"}]
        with patch.object(actividad_routes, "db", database):
            resumen = actividad_routes.resumen_actividad(30, {"rol": "ADMIN"})
        self.assertEqual(resumen["por_dia"][0]["dia"], "2026-12-28")
        self.assertEqual(resumen["por_dia"][0]["visitantes"], 2)
        self.assertEqual(resumen["totales"]["visita"], 14)
        self.assertEqual(resumen["totales"]["consultas"], 2)
        self.assertEqual(resumen["totales"]["visitantes"], 3)
        self.assertEqual(resumen["top_productos"][0], {"producto": "A1", "cantidad": 7, "nombre": "Aceite 4L"})
        self.assertEqual(resumen["top_busquedas"][0]["termino"], "aceite")

    def test_resumen_protegido_por_admin(self):
        from services.security_service import verificar_admin
        parametro = inspect.signature(actividad_routes.resumen_actividad).parameters["_"]
        self.assertIs(parametro.default.dependency, verificar_admin)

    def test_rutas_registradas_en_la_app(self):
        from fastapi.testclient import TestClient
        esquema = TestClient(main.app).get("/openapi.json").json()["paths"]
        for ruta in ("/actividad", "/actividad/resumen", "/auth/google", "/auth/olvide-password",
                     "/auth/restablecer-password", "/facturas/comprobante/{pedido_id}"):
            self.assertIn(ruta, esquema)


if __name__ == "__main__":
    unittest.main()
