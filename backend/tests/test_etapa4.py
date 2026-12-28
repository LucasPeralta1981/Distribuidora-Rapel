"""Pruebas de la Etapa 4 (pagos y seguridad).

Base en memoria (tests/memoria_db.py): no se conectan a Mongo ni a Mercado Pago.
"""

import asyncio
import io
import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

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
from fastapi import HTTPException, UploadFile  # noqa: E402

import main  # noqa: E402
import routes.admin as admin_routes  # noqa: E402
import routes.auth as auth_routes  # noqa: E402
import routes.pagos as pagos_routes  # noqa: E402
import routes.pedidos as pedido_routes  # noqa: E402
import routes.seguridad as seguridad_routes  # noqa: E402
import routes.webhook as webhook_routes  # noqa: E402
import services.mercadopago_service as mercadopago_service  # noqa: E402
from models.crear_pedido import CrearPedido  # noqa: E402
from services import medios_pago_service, seguridad_service  # noqa: E402
from services.password_service import hash_password  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402
from tests.test_backend import make_request, make_signature  # noqa: E402

ADMIN = {"email": "admin@rapel.test", "rol": "ADMIN", "activo": True, "tipo": "B2C"}
CLIENTE = {"email": "c@x.com", "rol": "CLIENTE", "activo": True, "tipo": "B2C"}


def base():
    database = BaseMemoria()
    database.productos.insert_one({"codigo": "P1", "sku": "P1", "nombre": "Taladro", "marca": "EMTOP",
                                   "categoria": "Herramientas", "precio": 1000, "stock": 10, "activo": True})
    database.productos.insert_one({"codigo": "ACE1", "nombre": "Aceite", "precio": 0, "stock": 10,
                                   "activo": True, "venta_habilitada": False, "solo_consulta": True})
    database.clientes.insert_one({"email": "c@x.com", "nombre": "Carla Pérez", "rol": "CLIENTE",
                                  "activo": True, "limite_credito": 0, "saldo_cta_cte": 0})
    return database


def con_carrito(database, codigo="P1", cantidad=1, email="c@x.com"):
    database.carritos.insert_one({"cliente_email": email, "items": [{"codigo": codigo, "cantidad": cantidad}]})


def crear_pedido(database, medio="EFECTIVO", usuario=CLIENTE, **extra):
    with patch.object(pedido_routes, "db", database), \
            patch.object(pedido_routes, "descontar_stock", return_value=True):
        return pedido_routes.crear_desde_carrito(
            CrearPedido(cliente_email=usuario["email"], medio_pago=medio, **extra), usuario)


class Base(unittest.TestCase):
    def setUp(self):
        seguridad_service.CHECKOUT_POR_USUARIO.limpiar()
        seguridad_service.LOGIN_FALLIDOS_EMAIL.limpiar()
        seguridad_service.LOGIN_POR_IP.limpiar()


# ==========================================
# MEDIOS DE PAGO
# ==========================================

class MediosDePagoTests(Base):
    def test_por_defecto_igual_que_antes(self):
        database = base()
        codigos = [m["codigo"] for m in medios_pago_service.medios_disponibles(database, None)]
        self.assertEqual(codigos, ["MERCADOPAGO", "EFECTIVO"])

    def test_mercado_pago_oculto_sin_configurar(self):
        database = base()
        with patch.object(medios_pago_service, "mp_configurado", return_value=False):
            codigos = [m["codigo"] for m in medios_pago_service.medios_disponibles(database, None)]
        self.assertEqual(codigos, ["EFECTIVO"])

    def test_mp_configurado_acepta_nombres_nuevos_y_viejos(self):
        with patch.dict(os.environ, {"MP_ACCESS_TOKEN": "", "MERCADOPAGO_ACCESS_TOKEN": "",
                                     "BACKEND_PUBLIC_URL": "https://b"}), \
                patch.object(mercadopago_service, "ACCESS_TOKEN", ""):
            self.assertFalse(mercadopago_service.mp_configurado())
        with patch.dict(os.environ, {"MP_ACCESS_TOKEN": "APP_USR-x", "BACKEND_PUBLIC_URL": "https://b"}):
            self.assertTrue(mercadopago_service.mp_configurado())

    def test_transferencia_y_cuenta_corriente_se_activan_desde_admin(self):
        database = base()
        with patch.object(seguridad_routes, "db", database):
            seguridad_routes.actualizar_configuracion(seguridad_routes.ActualizarSeguridad(medios={
                "TRANSFERENCIA": {"activo": True, "cbu": "0000003100000000000001", "alias": "RAPEL.TANDIL"},
                "CUENTA_CORRIENTE": {"activo": True},
            }), ADMIN)
        cliente = database.clientes.find_one({"email": "c@x.com"})
        codigos = [m["codigo"] for m in medios_pago_service.medios_disponibles(database, cliente)]
        self.assertIn("TRANSFERENCIA", codigos)
        self.assertNotIn("CUENTA_CORRIENTE", codigos)  # el cliente no está habilitado
        self.assertEqual(medios_pago_service.datos_transferencia(database)["alias"], "RAPEL.TANDIL")
        fila = database.auditoria.find_one({"entidad": "medios_pago"})
        self.assertTrue(fila["sensible"])

    def test_pedido_con_medio_apagado_se_rechaza(self):
        database = base()
        con_carrito(database)
        with self.assertRaises(HTTPException) as error:
            crear_pedido(database, "TRANSFERENCIA")
        self.assertEqual(error.exception.status_code, 409)
        with self.assertRaises(HTTPException) as error:
            crear_pedido(database, "BITCOIN")
        self.assertEqual(error.exception.status_code, 400)

    def test_productos_solo_consulta_no_se_venden(self):
        database = base()
        con_carrito(database, codigo="ACE1")
        with self.assertRaises(HTTPException) as error:
            crear_pedido(database)
        self.assertEqual(error.exception.status_code, 409)
        self.assertIn("consulta", error.exception.detail)
        self.assertEqual(database.pedidos.count_documents({}), 0)


class CuentaCorrienteTests(Base):
    def setUp(self):
        super().setUp()
        self.db = base()
        self.db.configuracion.insert_one({"_id": "medios_pago", "CUENTA_CORRIENTE": {"activo": True}})
        self.db.clientes.update_one({"email": "c@x.com"}, {"$set": {
            "cuenta_corriente_habilitada": True, "limite_credito": 2500, "saldo_cta_cte": 0,
            "estado_cliente": "MAYORISTA"}})

    def test_carga_saldo_y_respeta_limite(self):
        con_carrito(self.db, cantidad=2)
        resultado = crear_pedido(self.db, "CUENTA_CORRIENTE")
        self.assertEqual(resultado["medio_pago"], "CUENTA_CORRIENTE")
        self.assertEqual(self.db.clientes.find_one({"email": "c@x.com"})["saldo_cta_cte"], 2000)
        con_carrito(self.db, cantidad=1)
        with self.assertRaises(HTTPException) as error:
            crear_pedido(self.db, "CUENTA_CORRIENTE")
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(self.db.clientes.find_one({"email": "c@x.com"})["saldo_cta_cte"], 2000)

    def test_cancelar_o_pagar_libera_el_saldo(self):
        con_carrito(self.db, cantidad=2)
        pedido_id = crear_pedido(self.db, "CUENTA_CORRIENTE")["pedido_id"]
        with patch.object(admin_routes, "db", self.db), patch.object(admin_routes, "crear_factura", return_value=None):
            admin_routes.registrar_pago_manual(pedido_id, admin_routes.RegistrarPago(
                medio="CUENTA_CORRIENTE", nota="Pagó la cuenta en mostrador"), ADMIN)
        self.assertEqual(self.db.clientes.find_one({"email": "c@x.com"})["saldo_cta_cte"], 0)
        pedido = self.db.pedidos.find_one({"_id": ObjectId(pedido_id)})
        self.assertFalse(pedido["cuenta_corriente_cargada"])
        # Idempotente: liberar otra vez no resta de nuevo.
        self.assertFalse(medios_pago_service.liberar_cuenta_corriente(self.db, pedido))

    def test_moroso_no_puede_usar_cuenta_corriente(self):
        self.db.clientes.update_one({"email": "c@x.com"}, {"$set": {"estado_cliente": "MOROSO"}})
        cliente = self.db.clientes.find_one({"email": "c@x.com"})
        self.assertFalse(medios_pago_service.cuenta_corriente_de(cliente)["habilitada"])

    def test_admin_ve_y_ajusta_con_motivo(self):
        with patch.object(seguridad_routes, "db", self.db):
            filas = seguridad_routes.cuentas_corrientes()
            self.assertEqual(filas[0]["disponible"], 2500)
            with self.assertRaises(HTTPException):
                seguridad_routes.actualizar_cuenta_corriente("c@x.com", seguridad_routes.CuentaCorriente(
                    limite_credito=5000, motivo="x"), ADMIN)
            seguridad_routes.actualizar_cuenta_corriente("c@x.com", seguridad_routes.CuentaCorriente(
                limite_credito=5000, motivo="Aumento acordado con el cliente"), ADMIN)
        fila = self.db.auditoria.find_one({"entidad": "cuenta_corriente"})
        self.assertEqual(fila["antes"], {"disponible": 2500, "limite_credito": 2500})
        self.assertEqual(fila["motivo"], "Aumento acordado con el cliente")


# ==========================================
# ANTIFRAUDE
# ==========================================

class AntifraudeTests(Base):
    def setUp(self):
        super().setUp()
        self.db = base()
        self.db.clientes.update_one({"email": "c@x.com"}, {"$set": {"fecha_registro": datetime.now()}})

    def activar(self, **extra):
        self.db.configuracion.insert_one({"_id": "antifraude", "activo": True, "monto_alto": 1500, **extra})

    def test_apagado_por_defecto_no_agrega_nada(self):
        con_carrito(self.db, cantidad=5)
        crear_pedido(self.db)
        pedido = self.db.pedidos.find_one({})
        self.assertNotIn("riesgo", pedido)
        self.assertNotIn("revision", pedido)

    def test_cuenta_nueva_con_monto_alto_queda_para_revisar_sin_bloquear(self):
        self.activar(umbral_revision=40)
        con_carrito(self.db, cantidad=5)
        resultado = crear_pedido(self.db)
        self.assertTrue(resultado["ok"])
        pedido = self.db.pedidos.find_one({})
        self.assertEqual(pedido["revision"]["estado"], "PENDIENTE")
        self.assertIn("Cuenta nueva con monto alto", pedido["riesgo"]["motivos"])
        self.assertNotIn("en_revision", resultado)  # el cliente no ve la marca

    def test_senales_de_riesgo(self):
        configuracion = dict(seguridad_service.ANTIFRAUDE_PREDETERMINADO, activo=True, monto_alto=10 ** 9)
        for _ in range(3):
            self.db.pagos.insert_one({"cliente_email": "c@x.com", "estado": "RECHAZADO", "fecha": datetime.now()})
            self.db.pedidos.insert_one({"cliente_email": "c@x.com", "fecha": datetime.now()})
        self.db.clientes.insert_one({"email": "malo@x.com", "estado_cliente": "BLOQUEADO", "cuit": "20-30111222-3"})
        cliente = self.db.clientes.find_one({"email": "c@x.com"})
        riesgo = seguridad_service.evaluar_riesgo(self.db, cliente, {
            "cliente_email": "c@x.com", "total": 100, "nombre_facturacion": "Juan Gómez",
            "dni_cuit": "30111222"}, configuracion)
        texto = " | ".join(riesgo["motivos"])
        self.assertIn("pagos rechazados", texto)
        self.assertIn("pedidos en", texto)
        self.assertIn("Nombre de facturación", texto)
        self.assertIn("cliente bloqueado", texto)
        self.assertEqual(riesgo["puntaje"], 100)
        self.assertTrue(riesgo["revisar"])

    def test_evaluar_riesgo_nunca_rompe(self):
        self.assertEqual(seguridad_service.evaluar_riesgo(object(), None, {}, None)["puntaje"], 0)

    def test_aprobar_y_cancelar_revision_con_motivo(self):
        self.activar(umbral_revision=40)
        con_carrito(self.db, cantidad=5)
        pedido_id = crear_pedido(self.db)["pedido_id"]
        con_carrito(self.db, cantidad=5)
        otro_id = crear_pedido(self.db)["pedido_id"]
        with patch.object(seguridad_routes, "db", self.db), \
                patch.object(seguridad_routes, "devolver_stock_pedido") as devolver:
            self.assertEqual(len(seguridad_routes.pedidos_en_revision("PENDIENTE")), 2)
            with self.assertRaises(HTTPException):
                seguridad_routes.aprobar_revision(pedido_id, seguridad_routes.DecisionRevision(motivo="ok"), ADMIN)
            seguridad_routes.aprobar_revision(
                pedido_id, seguridad_routes.DecisionRevision(motivo="Cliente conocido, llamé"), ADMIN)
            seguridad_routes.cancelar_revision(
                otro_id, seguridad_routes.DecisionRevision(motivo="Datos falsos confirmados"), ADMIN)
            self.assertEqual(len(seguridad_routes.pedidos_en_revision("PENDIENTE")), 0)
            sensibles = seguridad_routes.acciones_sensibles(200)
        devolver.assert_called_once_with(otro_id)
        self.assertEqual(self.db.pedidos.find_one({"_id": ObjectId(otro_id)})["estado"], "CANCELADO")
        self.assertEqual({f["accion"] for f in sensibles}, {"aprobar_revision", "cancelar_por_revision"})

    def test_verificacion_email_solo_si_esta_configurada(self):
        cliente = {"email": "c@x.com", "email_verificado": False}
        with patch("services.email_service.smtp_configurado", return_value=True):
            self.assertFalse(seguridad_service.requiere_verificacion_email(self.db, cliente, 999999))
            self.activar(verificacion_email_monto=5000)
            self.assertTrue(seguridad_service.requiere_verificacion_email(self.db, cliente, 6000))
            self.assertFalse(seguridad_service.requiere_verificacion_email(self.db, cliente, 4000))
            # Cuentas viejas (sin el campo) y verificadas no se frenan.
            self.assertFalse(seguridad_service.requiere_verificacion_email(self.db, {"email": "v@x.com"}, 6000))
            # Después del primer pago online aprobado, ya no se pide.
            self.db.pagos.insert_one({"cliente_email": "c@x.com", "estado": "APROBADO", "medio_pago": "Mercado Pago"})
            self.assertFalse(seguridad_service.requiere_verificacion_email(self.db, cliente, 6000))
        with patch("services.email_service.smtp_configurado", return_value=False):
            self.assertFalse(seguridad_service.requiere_verificacion_email(self.db, {"email": "n@x.com",
                                                                                      "email_verificado": False}, 6000))

    def test_crear_link_pide_verificar_email_y_luego_confirma(self):
        self.activar(verificacion_email_monto=500)
        self.db.clientes.update_one({"email": "c@x.com"}, {"$set": {"email_verificado": False}})
        con_carrito(self.db, cantidad=1)
        pedido_id = crear_pedido(self.db, "MERCADOPAGO")["pedido_id"]
        with patch.object(pagos_routes, "db", self.db), patch.object(seguridad_routes, "db", self.db), \
                patch("services.email_service.smtp_configurado", return_value=True), \
                patch.object(seguridad_routes, "smtp_configurado", return_value=True), \
                patch.object(seguridad_routes, "enviar_email") as enviar, \
                patch.object(pagos_routes, "crear_preferencia") as preferencia:
            with self.assertRaises(HTTPException) as error:
                pagos_routes.crear_link_pago(pedido_id, CLIENTE)
            self.assertEqual(error.exception.detail["codigo"], "EMAIL_NO_VERIFICADO")
            preferencia.assert_not_called()
            enlace = enviar.call_args.args[2].split("token=")[1].split()[0]
            seguridad_routes.confirmar_verificacion(seguridad_routes.ConfirmarEmail(token=enlace))
            preferencia.return_value = {"preference_id": "pref", "checkout_url": "https://mp/x"}
            resultado = pagos_routes.crear_link_pago(pedido_id, CLIENTE)
        self.assertEqual(resultado["checkout_url"], "https://mp/x")
        self.assertEqual(preferencia.call_args.kwargs["payer_email"], "c@x.com")

    def test_login_frena_despues_de_varios_fallidos(self):
        self.db.clientes.update_one({"email": "c@x.com"}, {"$set": {"password": hash_password("clave-correcta-123")}})
        with patch.object(auth_routes, "db", self.db):
            for _ in range(seguridad_service.LOGIN_FALLIDOS_EMAIL.maximo):
                with self.assertRaises(HTTPException) as error:
                    auth_routes.login({"email": "c@x.com", "password": "mal"})
                self.assertEqual(error.exception.status_code, 401)
            with self.assertRaises(HTTPException) as error:
                auth_routes.login({"email": "c@x.com", "password": "clave-correcta-123"})
            self.assertEqual(error.exception.status_code, 429)
            seguridad_service.LOGIN_FALLIDOS_EMAIL.limpiar()
            self.assertIn("token", auth_routes.login({"email": "c@x.com", "password": "clave-correcta-123"}))

    def test_limite_de_checkout(self):
        limitador = seguridad_service.LimitadorIntentos(2, 60)
        self.assertFalse(limitador.sumar("a"))
        self.assertFalse(limitador.sumar("a"))
        self.assertTrue(limitador.sumar("a"))
        self.assertFalse(limitador.sumar("b"))

    def test_rutas_nuevas_registradas(self):
        from fastapi.testclient import TestClient
        rutas = TestClient(main.app).get("/openapi.json").json()["paths"]
        for ruta in ("/pagos/metodos", "/pagos/comprobante/{pedido_id}", "/seguridad/revision",
                     "/seguridad/acciones-sensibles", "/seguridad/integridad", "/auth/verificar-email/confirmar"):
            self.assertIn(ruta, rutas)


# ==========================================
# TRANSFERENCIA Y COMPROBANTE
# ==========================================

class ComprobanteTests(Base):
    def setUp(self):
        super().setUp()
        self.db = base()
        self.db.configuracion.insert_one({"_id": "medios_pago", "TRANSFERENCIA": {"activo": True, "alias": "RAPEL"}})
        con_carrito(self.db)
        self.pedido_id = crear_pedido(self.db, "TRANSFERENCIA")["pedido_id"]

    def subir(self, contenido, usuario=CLIENTE, pedido_id=None):
        archivo = UploadFile(file=io.BytesIO(contenido), filename="comprobante.pdf")
        with patch.object(seguridad_routes, "db", self.db):
            return asyncio.run(seguridad_routes.subir_comprobante(pedido_id or self.pedido_id, archivo, usuario))

    def test_cliente_sube_comprobante_y_admin_marca_pagado(self):
        with patch.object(seguridad_routes, "db", self.db):
            datos = seguridad_routes.datos_transferencia_pedido(self.pedido_id, CLIENTE)
        self.assertEqual(datos["datos"]["alias"], "RAPEL")
        self.assertTrue(self.subir(b"%PDF-1.4 comprobante")["ok"])
        with patch.object(seguridad_routes, "db", self.db):
            self.assertEqual(len(seguridad_routes.comprobantes_pendientes()), 1)
            archivo = seguridad_routes.descargar_comprobante(self.pedido_id, ADMIN)
        self.assertEqual(archivo.media_type, "application/pdf")
        with patch.object(admin_routes, "db", self.db), patch.object(admin_routes, "crear_factura", return_value={"numero": 3}):
            with self.assertRaises(HTTPException) as error:
                admin_routes.registrar_pago_manual(self.pedido_id, admin_routes.RegistrarPago(medio="TRANSFERENCIA"), ADMIN)
            self.assertEqual(error.exception.status_code, 400)
            admin_routes.registrar_pago_manual(self.pedido_id, admin_routes.RegistrarPago(
                medio="TRANSFERENCIA", nota="Acreditada en Banco Provincia"), ADMIN)
        pedido = self.db.pedidos.find_one({"_id": ObjectId(self.pedido_id)})
        self.assertEqual(pedido["estado_pago"], "APROBADO")
        self.assertEqual(pedido["comprobante"]["estado"], "APROBADO")
        self.assertEqual(self.db.pagos.find_one({"pedido_id": self.pedido_id})["motivo"], "Acreditada en Banco Provincia")
        auditoria = self.db.auditoria.find_one({"accion": "marcar_pagado"})
        self.assertEqual(auditoria["antes"]["estado_pago"], "PENDIENTE")
        self.assertTrue(auditoria["sensible"])

    def test_rechaza_archivos_no_permitidos_y_ajenos(self):
        with self.assertRaises(HTTPException) as error:
            self.subir(b"MZ ejecutable")
        self.assertEqual(error.exception.status_code, 415)
        with self.assertRaises(HTTPException) as error:
            self.subir(b"%PDF", usuario={"email": "otro@x.com", "rol": "CLIENTE"})
        self.assertEqual(error.exception.status_code, 403)


# ==========================================
# CONTROL INTERNO
# ==========================================

class ControlInternoTests(Base):
    def setUp(self):
        super().setUp()
        self.db = base()
        con_carrito(self.db)
        self.pedido_id = crear_pedido(self.db)["pedido_id"]

    def test_no_se_marca_pagado_por_cambio_de_estado(self):
        with patch.object(pedido_routes, "db", self.db):
            for estado in ("PAGADO", "APROBADO", "CANCELADO"):
                with self.assertRaises(HTTPException) as error:
                    pedido_routes.cambiar_estado(self.pedido_id, estado, ADMIN)
                self.assertEqual(error.exception.status_code, 400)
            self.assertEqual(pedido_routes.cambiar_estado(self.pedido_id, "preparando", ADMIN)["estado"], "PREPARANDO")

    def test_ajuste_de_total_con_motivo_auditado_y_resellado(self):
        with patch.object(seguridad_routes, "db", self.db):
            with self.assertRaises(HTTPException):
                seguridad_routes.ajustar_total(self.pedido_id, seguridad_routes.AjusteImportes(total=900, motivo="-"), ADMIN)
            seguridad_routes.ajustar_total(self.pedido_id, seguridad_routes.AjusteImportes(
                total=900, motivo="Descuento por pago contado acordado"), ADMIN)
            self.assertEqual(seguridad_routes.integridad(500)["alterados"], [])
        pedido = self.db.pedidos.find_one({"_id": ObjectId(self.pedido_id)})
        self.assertEqual(pedido["total"], 900)
        self.assertEqual(pedido["ajuste_manual"], -100)
        self.assertEqual(seguridad_service.verificar_sello(pedido), "OK")
        fila = self.db.auditoria.find_one({"accion": "ajustar_total"})
        self.assertEqual((fila["antes"], fila["despues"]), ({"total": 1000.0}, {"total": 900.0}))

    def test_cambio_silencioso_en_base_se_detecta(self):
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)}, {"$set": {"total": 1}})
        with patch.object(seguridad_routes, "db", self.db):
            resultado = seguridad_routes.integridad(500)
        self.assertEqual(resultado["alterados"][0]["_id"], self.pedido_id)
        self.assertEqual(resultado["alterados"][0]["integridad"], "ALTERADO")

    def test_pagado_sin_registro_se_detecta(self):
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)}, {"$set": {"estado_pago": "APROBADO"}})
        with patch.object(seguridad_routes, "db", self.db):
            self.assertEqual(len(seguridad_routes.integridad(500)["pagados_sin_registro"]), 1)

    def test_no_se_ajusta_un_pedido_pagado(self):
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)}, {"$set": {"estado_pago": "APROBADO"}})
        with patch.object(seguridad_routes, "db", self.db), self.assertRaises(HTTPException) as error:
            seguridad_routes.ajustar_total(self.pedido_id, seguridad_routes.AjusteImportes(
                total=10, motivo="Intento de cambio"), ADMIN)
        self.assertEqual(error.exception.status_code, 409)

    def test_cliente_no_ve_campos_internos(self):
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)}, {"$set": {
            "revision": {"estado": "PENDIENTE"}, "riesgo": {"puntaje": 90},
            "comprobante": {"archivo_id": "x", "estado": "RECIBIDO"}}})
        with patch.object(pedido_routes, "db", self.db):
            propio = pedido_routes.obtener_pedido(self.pedido_id, CLIENTE)
            lista = pedido_routes.pedidos_por_cliente("c@x.com", CLIENTE)
            admin = pedido_routes.obtener_pedido(self.pedido_id, ADMIN)
        for pedido in (propio, lista[0]):
            for campo in ("revision", "riesgo", "sello"):
                self.assertNotIn(campo, pedido)
            self.assertNotIn("archivo_id", pedido["comprobante"])
        self.assertIn("revision", admin)
        self.assertIn("sello", admin)

    def test_sello_sin_clave_no_rompe(self):
        with patch.dict(os.environ, {"JWT_SECRET": "", "SELLO_PEDIDOS_SECRET": ""}):
            self.assertIsNone(seguridad_service.sellar({"total": 1}))
            self.assertEqual(seguridad_service.verificar_sello({"sello": "x", "total": 1}), "SIN_SELLO")


# ==========================================
# MERCADO PAGO: PREFERENCIA Y WEBHOOK
# ==========================================

class MercadoPagoTests(Base):
    def test_preferencia_desde_el_pedido(self):
        class Sdk:
            def preference(self):
                return self

            def create(self, datos):
                self.datos = datos
                return {"response": {"id": "pref-1", "init_point": "https://mp/init"}}

        sdk = Sdk()
        with patch.object(mercadopago_service, "_get_sdk", return_value=sdk):
            resultado = mercadopago_service.crear_preferencia("Pedido RAPEL abc", 1234.5, payer_email="c@x.com",
                                                              pedido_id="abc")
        self.assertEqual(resultado["checkout_url"], "https://mp/init")
        self.assertEqual(sdk.datos["external_reference"], "abc")
        self.assertEqual(sdk.datos["items"][0]["unit_price"], 1234.5)
        self.assertEqual(sdk.datos["payer"], {"email": "c@x.com"})
        self.assertIn({"id": "ticket"}, sdk.datos["payment_methods"]["excluded_payment_types"])
        self.assertIn("pago/resultado?pedido_id=abc", sdk.datos["back_urls"]["success"])
        with patch.object(mercadopago_service, "_get_sdk", return_value=sdk), self.assertRaises(RuntimeError):
            mercadopago_service.crear_preferencia("Pedido RAPEL abc", 0)

    def notificar(self, database, detalle, payment_id="pay-9"):
        request = make_request(
            "POST", f"/webhook/?type=payment&data.id={payment_id}", {"data": {"id": payment_id}},
            {"x-signature": make_signature(payment_id, "req-9"), "x-request-id": "req-9"})
        with patch.object(webhook_routes, "db", database), \
                patch.object(webhook_routes, "obtener_pago", return_value={"status": 200, "response": detalle}), \
                patch("services.pago_service.db", database), patch("services.pedido_service.db", database):
            return asyncio.run(webhook_routes.recibir_webhook(request))

    def test_pendiente_es_idempotente_y_no_pisa_aprobado(self):
        database = base()
        pedido_id = str(database.pedidos.insert_one({"total": 1000, "cliente_email": "c@x.com",
                                                     "estado": "PENDIENTE", "estado_pago": "PENDIENTE"}).inserted_id)
        detalle = {"status": "in_process", "transaction_amount": 1000, "external_reference": pedido_id}
        self.notificar(database, detalle)
        self.notificar(database, detalle)
        self.assertEqual(database.pagos.count_documents({"payment_id": "pay-9"}), 1)
        self.assertEqual(database.pagos.find_one({})["estado"], "PENDIENTE")
        database.pagos.update_one({"payment_id": "pay-9"}, {"$set": {"estado": "APROBADO"}})
        self.notificar(database, detalle)
        self.assertEqual(database.pagos.find_one({})["estado"], "APROBADO")

    def test_aprobado_sobre_pedido_cancelado_queda_para_revision(self):
        database = base()
        pedido_id = str(database.pedidos.insert_one({"total": 1000, "cliente_email": "c@x.com",
                                                     "estado": "CANCELADO", "estado_pago": "PENDIENTE",
                                                     "stock_devuelto": True}).inserted_id)
        with patch.object(webhook_routes, "marcar_pagado") as marcar, patch.object(webhook_routes, "crear_factura") as factura:
            resultado = self.notificar(database, {"status": "approved", "transaction_amount": 1000,
                                                  "currency_id": "ARS", "external_reference": pedido_id})
        self.assertTrue(resultado["ok"])
        marcar.assert_not_called()
        factura.assert_not_called()
        pedido = database.pedidos.find_one({})
        self.assertEqual(pedido["estado"], "CANCELADO")
        self.assertEqual(pedido["revision"]["estado"], "PENDIENTE")
        self.assertEqual(database.pagos.find_one({})["estado"], "APROBADO")

    def test_monto_distinto_marca_revision_y_no_aprueba(self):
        database = base()
        pedido_id = str(database.pedidos.insert_one({"total": 1000, "cliente_email": "c@x.com",
                                                     "estado": "PENDIENTE"}).inserted_id)
        with patch.object(webhook_routes, "marcar_pagado") as marcar, \
                patch.object(webhook_routes.logging, "exception"), self.assertRaises(HTTPException):
            self.notificar(database, {"status": "approved", "transaction_amount": 10,
                                      "external_reference": pedido_id})
        marcar.assert_not_called()
        self.assertEqual(database.pedidos.find_one({})["revision"]["estado"], "PENDIENTE")

    def test_firma_invalida_se_rechaza(self):
        request = make_request("POST", "/webhook/?type=payment&data.id=pay-1", {"data": {"id": "pay-1"}},
                               {"x-signature": "ts=1,v1=deadbeef", "x-request-id": "r"})
        with self.assertRaises(HTTPException) as error:
            asyncio.run(webhook_routes.recibir_webhook(request))
        self.assertEqual(error.exception.status_code, 401)


class MigracionTests(unittest.TestCase):
    def test_simulacion_no_escribe_y_aplicar_es_idempotente(self):
        from scripts import migracion_etapa4
        database = BaseMemoria()
        database.pedidos.insert_one({"total": 1})
        simuladas = migracion_etapa4.crear_indices(database, aplicar=False)
        self.assertEqual(len(simuladas), len(migracion_etapa4.INDICES))
        self.assertEqual(database.pedidos.index_information(), {"_id_": {}})
        migracion_etapa4.crear_indices(database, aplicar=True)
        self.assertEqual(migracion_etapa4.crear_indices(database, aplicar=True), [])


if __name__ == "__main__":
    unittest.main()
