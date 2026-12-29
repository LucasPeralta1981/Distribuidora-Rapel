"""admin-hoy (29/12/2026): bandeja "Hoy", ficha de pedido del admin, notas
internas, aviso de pago en segundo plano y mayoristas por aprobar.

Base en memoria (tests/memoria_db.py): no se conectan a Mongo, ARCA ni SMTP.
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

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
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import routes.admin as admin_routes  # noqa: E402
import routes.auth as auth_routes  # noqa: E402
import routes.clientes as clientes_routes  # noqa: E402
import routes.pedidos as pedido_routes  # noqa: E402
from models.cliente import Cliente  # noqa: E402
from services import bandeja_hoy_service  # noqa: E402
from services.security_service import verificar_admin  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402

ADMIN = {"email": "admin@rapel.test", "rol": "ADMIN"}
AHORA = datetime(2026, 12, 29, 15, 0)


def _pedido(db, estado="PENDIENTE", pago="PENDIENTE", horas=1, **extra):
    doc = {
        "estado": estado, "estado_pago": pago, "total": 1000, "cliente_email": "taller@x.com",
        "items": [{"codigo": "A", "nombre": "Amoladora", "cantidad": 1, "precio": 1000, "subtotal": 1000}],
        "fecha": AHORA - timedelta(hours=horas), "tipo_entrega": "RETIRO",
    }
    doc.update(extra)
    return str(db.pedidos.insert_one(doc).inserted_id)


def _ids(bloque):
    return [p["_id"] for p in bloque["pedidos"]]


class BandejaHoy(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()
        self.db.clientes.insert_one({"email": "taller@x.com", "nombre": "Juan", "apellido": "Pérez",
                                     "telefono": "249 431-8727", "tipo": "B2B", "empresa": "Taller Juan"})

    def _bandeja(self, limite=8):
        with patch.object(admin_routes, "db", self.db):
            return admin_routes.bandeja_hoy(limite)

    def test_reparte_en_los_cuatro_grupos(self):
        nuevo = _pedido(self.db, horas=2)
        pagado = _pedido(self.db, "PAGADO", "APROBADO", horas=5, visto_admin=True)
        preparando = _pedido(self.db, "PREPARANDO", "APROBADO", horas=30, visto_admin=True)
        viejo_sin_pagar = _pedido(self.db, horas=72, visto_admin=True)
        despachado = _pedido(self.db, "DESPACHADO", "APROBADO", horas=10, tipo_entrega="ENVIO")
        entregado_cta_cte = _pedido(self.db, "ENTREGADO", "PENDIENTE", horas=100, medio_pago="CUENTA_CORRIENTE")
        _pedido(self.db, "ENTREGADO", "APROBADO", horas=3)
        _pedido(self.db, "CANCELADO", "PENDIENTE", horas=3)
        _pedido(self.db, "CANCELADO", "DEVUELTO", horas=3)

        grupos = self._bandeja()["grupos"]
        self.assertEqual(_ids(grupos["nuevos"]), [nuevo])
        self.assertEqual(sorted(_ids(grupos["para_preparar"])), sorted([pagado, preparando]))
        # Por cobrar: el más viejo primero (cola).
        self.assertEqual(_ids(grupos["por_cobrar"]), [entregado_cta_cte, viejo_sin_pagar, nuevo])
        self.assertEqual(_ids(grupos["para_entregar"]), [despachado])
        self.assertEqual(grupos["por_cobrar"]["total"], 3)
        self.assertEqual(grupos["por_cobrar"]["monto"], 3000)

    def test_fila_trae_cliente_antiguedad_y_nada_de_renglones(self):
        _pedido(self.db, horas=48)
        fila = self._bandeja()["grupos"]["por_cobrar"]["pedidos"][0]
        self.assertEqual(fila["cliente_nombre"], "Juan Pérez")
        self.assertEqual(fila["cliente_empresa"], "Taller Juan")
        self.assertEqual(fila["cliente_telefono"], "249 431-8727")
        self.assertEqual(fila["cliente_tipo"], "B2B")
        self.assertGreaterEqual(fila["horas"], 48)
        self.assertNotIn("items", fila)

    def test_limite_por_grupo_y_total_completo(self):
        for horas in range(12):
            _pedido(self.db, horas=horas + 1)
        grupos = self._bandeja(limite=5)["grupos"]
        self.assertEqual(len(grupos["por_cobrar"]["pedidos"]), 5)
        self.assertEqual(grupos["por_cobrar"]["total"], 12)
        # Nuevos: el más reciente arriba.
        self.assertEqual(grupos["nuevos"]["pedidos"][0]["horas"], min(p["horas"] for p in grupos["nuevos"]["pedidos"]))

    def test_cuenta_mayoristas_por_aprobar(self):
        self.db.clientes.insert_one({"email": "a@x.com", "solicitud_mayorista": {"estado": "PENDIENTE"}})
        self.db.clientes.insert_one({"email": "b@x.com", "solicitud_mayorista": {"estado": "RECHAZADA"}})
        self.assertEqual(self._bandeja()["mayoristas_por_aprobar"], 1)

    def test_una_accion_saca_al_pedido_de_nuevos(self):
        pedido = _pedido(self.db, "PAGADO", "APROBADO")
        self.assertEqual(_ids(self._bandeja()["grupos"]["nuevos"]), [pedido])
        with patch.object(admin_routes, "db", self.db):
            admin_routes.preparar_pedido(pedido, ADMIN)
        grupos = self._bandeja()["grupos"]
        self.assertEqual(_ids(grupos["nuevos"]), [])
        self.assertEqual(_ids(grupos["para_preparar"]), [pedido])

    def test_filtro_usa_estados_abiertos(self):
        filtro = bandeja_hoy_service.filtro_bandeja()
        self.assertIn("$or", filtro)
        self.assertNotIn("items", bandeja_hoy_service.PROYECCION_BANDEJA)

    def test_fechas_sin_zona_se_toman_como_utc(self):
        ahora = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(bandeja_hoy_service.horas_desde(datetime(2026, 12, 29, 9, 0), ahora), 3.0)
        self.assertIsNone(bandeja_hoy_service.horas_desde(None, ahora))


class FichaPedido(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()
        self.db.clientes.insert_one({"email": "taller@x.com", "nombre": "Juan", "telefono": "2494318727",
                                     "tipo": "B2C", "password": "secreto"})

    def _ficha(self, pedido_id, **kw):
        with patch.object(admin_routes, "db", self.db):
            return admin_routes.ficha_pedido(pedido_id, **kw)

    def test_ficha_completa_y_marca_visto(self):
        pedido_id = _pedido(self.db, "PREPARANDO", "APROBADO",
                            fecha_pago=AHORA, fecha_preparando=AHORA + timedelta(minutes=5),
                            nota_pago="Transferencia Galicia")
        self.db.pagos.insert_one({"pedido_id": pedido_id, "monto": 1000, "medio_pago": "TRANSFERENCIA",
                                  "estado": "APROBADO", "fecha": AHORA})
        self.db.facturas.insert_one({"pedido_id": pedido_id, "numero": 12, "archivo_id": "x"})
        self.db.auditoria.insert_one({"referencia": pedido_id, "accion": "estado", "usuario": "admin@rapel.test",
                                      "despues": {"estado": "PREPARANDO"}, "fecha": AHORA + timedelta(minutes=5)})
        ficha = self._ficha(pedido_id)
        self.assertEqual(ficha["cliente"]["nombre"], "Juan")
        self.assertEqual(ficha["cliente"]["tipo"], "B2C")
        self.assertEqual(ficha["cliente"]["pedidos"], 1)
        self.assertNotIn("password", ficha["cliente"])
        self.assertEqual(ficha["pagos"][0]["medio_pago"], "TRANSFERENCIA")
        self.assertEqual(ficha["factura_interna"], {"numero": 12})
        self.assertEqual(ficha["pedido"]["items"][0]["nombre"], "Amoladora")
        textos = [e["texto"] for e in ficha["historial"]]
        self.assertEqual(textos, ["Pedido recibido", "Pago registrado", "En preparación"])
        # La línea de Auditoría se suma a la fecha ya guardada (quién lo hizo), sin repetir.
        self.assertEqual(ficha["historial"][2]["por"], "admin@rapel.test")
        self.assertTrue(self.db.pedidos.find_one({"_id": ObjectId(pedido_id)})["visto_admin"])

    def test_despachado_de_retiro_se_lee_listo_para_retirar(self):
        pedido_id = _pedido(self.db, "DESPACHADO", "APROBADO", fecha_despachado=AHORA)
        textos = [e["texto"] for e in self._ficha(pedido_id)["historial"]]
        self.assertIn("Listo para retirar", textos)

    def test_ficha_404_y_400(self):
        with self.assertRaises(HTTPException) as error:
            self._ficha(str(ObjectId()))
        self.assertEqual(error.exception.status_code, 404)
        with self.assertRaises(HTTPException) as error:
            self._ficha("no-es-un-id")
        self.assertEqual(error.exception.status_code, 400)

    def test_sin_marcar_visto(self):
        pedido_id = _pedido(self.db)
        self._ficha(pedido_id, marcar_visto=False)
        self.assertNotIn("visto_admin", self.db.pedidos.find_one({"_id": ObjectId(pedido_id)}))

    def test_notas_internas_y_el_cliente_no_las_ve(self):
        pedido_id = _pedido(self.db)
        with patch.object(admin_routes, "db", self.db):
            admin_routes.agregar_nota(pedido_id, admin_routes.NotaInterna(texto="Lo retira el hermano"), ADMIN)
            respuesta = admin_routes.agregar_nota(pedido_id, admin_routes.NotaInterna(texto="Llamar antes"), ADMIN)
        self.assertEqual([n["texto"] for n in respuesta["notas_internas"]], ["Lo retira el hermano", "Llamar antes"])
        self.assertEqual(respuesta["notas_internas"][0]["por"], "admin@rapel.test")
        self.assertEqual(len(self._ficha(pedido_id)["notas_internas"]), 2)
        pedido = self.db.pedidos.find_one({"_id": ObjectId(pedido_id)})
        vista = pedido_routes.vista_cliente(dict(pedido), {"email": "taller@x.com", "rol": "CLIENTE"})
        self.assertNotIn("notas_internas", vista)
        self.assertNotIn("visto_admin", vista)

    def test_nota_vacia_o_pedido_inexistente(self):
        with patch.object(admin_routes, "db", self.db):
            with self.assertRaises(HTTPException) as error:
                admin_routes.agregar_nota(_pedido(self.db), admin_routes.NotaInterna(texto="   "), ADMIN)
            self.assertEqual(error.exception.status_code, 400)
            with self.assertRaises(HTTPException) as error:
                admin_routes.agregar_nota(str(ObjectId()), admin_routes.NotaInterna(texto="hola"), ADMIN)
            self.assertEqual(error.exception.status_code, 404)

    def test_marcar_visto(self):
        pedido_id = _pedido(self.db)
        with patch.object(admin_routes, "db", self.db):
            self.assertTrue(admin_routes.marcar_visto(pedido_id)["ok"])
            with self.assertRaises(HTTPException):
                admin_routes.marcar_visto(str(ObjectId()))
        self.assertTrue(self.db.pedidos.find_one({"_id": ObjectId(pedido_id)})["visto_admin"])

    def test_cancelar_guarda_fecha(self):
        pedido_id = _pedido(self.db)
        with patch.object(admin_routes, "db", self.db), patch.object(admin_routes, "devolver_stock_pedido"):
            admin_routes.cancelar_pedido(pedido_id)
        self.assertIn("fecha_cancelado", self.db.pedidos.find_one({"_id": ObjectId(pedido_id)}))


class PagoEnSegundoPlano(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()

    def test_con_background_tasks_el_mail_no_se_manda_antes_de_responder(self):
        pedido_id = _pedido(self.db)
        tareas = BackgroundTasks()
        aviso = MagicMock()
        with patch.object(admin_routes, "db", self.db), \
                patch.object(admin_routes, "crear_factura", return_value={"numero": 3}), \
                patch.object(admin_routes.aviso_venta_service, "enviar_aviso_venta", aviso):
            respuesta = admin_routes.registrar_pago_manual(
                pedido_id, admin_routes.RegistrarPago(medio="EFECTIVO", nota="Pagó en el local"), ADMIN, tareas)
        self.assertTrue(respuesta["ok"])
        aviso.assert_not_called()
        self.assertEqual(len(tareas.tasks), 1)
        pedido = self.db.pedidos.find_one({"_id": ObjectId(pedido_id)})
        self.assertEqual(pedido["estado_pago"], "APROBADO")
        self.assertEqual(pedido["estado"], "PAGADO")
        self.assertTrue(pedido["visto_admin"])

    def test_por_http_responde_y_despues_avisa(self):
        pedido_id = _pedido(self.db)
        aviso = MagicMock()
        main.app.dependency_overrides[verificar_admin] = lambda: ADMIN
        try:
            with patch.object(admin_routes, "db", self.db), \
                    patch.object(admin_routes, "crear_factura", return_value={"numero": 4}), \
                    patch.object(admin_routes.aviso_venta_service, "enviar_aviso_venta", aviso):
                cliente = TestClient(main.app)
                r = cliente.put(f"/admin/pedido/{pedido_id}/registrar-pago",
                                json={"medio": "TRANSFERENCIA", "nota": "Transferencia recibida"})
        finally:
            main.app.dependency_overrides.pop(verificar_admin, None)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["numero_factura"], 4)
        aviso.assert_called_once()
        self.assertEqual(str(aviso.call_args.args[1]), pedido_id)

    def test_bandeja_por_http(self):
        _pedido(self.db)
        main.app.dependency_overrides[verificar_admin] = lambda: ADMIN
        try:
            with patch.object(admin_routes, "db", self.db):
                r = TestClient(main.app).get("/admin/hoy?limite=3")
        finally:
            main.app.dependency_overrides.pop(verificar_admin, None)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["grupos"]["por_cobrar"]["total"], 1)

    def test_bandeja_sin_token_da_401(self):
        r = TestClient(main.app).get("/admin/hoy")
        self.assertIn(r.status_code, (401, 403))


class MayoristasPorAprobar(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()

    def _cliente(self, **extra):
        doc = {"email": "taller@x.com", "nombre": "Juan", "tipo": "B2C", "lista_precio": "MINORISTA",
               "estado_cliente": "ACTIVO", "activo": True, "rol": "CLIENTE"}
        doc.update(extra)
        self.db.clientes.insert_one(doc)

    def _tipo(self, tipo, **kw):
        with patch.object(clientes_routes, "db", self.db), patch.object(clientes_routes.auditoria_service, "registrar"):
            return clientes_routes.cambiar_tipo_cliente(
                "taller@x.com", clientes_routes.CambioTipoCliente(tipo=tipo, **kw), ADMIN)

    def test_aprobar_solicitud_pasa_a_taller_comercio(self):
        self._cliente(solicitud_mayorista={"estado": "PENDIENTE", "empresa": "Taller Juan", "cuit": "20-28759895-6",
                                           "fecha": AHORA})
        respuesta = self._tipo("B2B")
        self.assertEqual(respuesta, {"ok": True, "tipo": "B2B", "estado_cliente": "MAYORISTA"})
        cliente = self.db.clientes.find_one({"email": "taller@x.com"})
        self.assertEqual(cliente["tipo"], "B2B")
        self.assertEqual(cliente["lista_precio"], "MAYORISTA")
        self.assertEqual(cliente["empresa"], "Taller Juan")
        self.assertEqual(cliente["cuit"], "20-28759895-6")
        self.assertEqual(cliente["solicitud_mayorista"]["estado"], "APROBADA")

    def test_convertir_cuenta_comun_sin_solicitud_y_volver(self):
        self._cliente()
        self._tipo("B2B", empresa="Gomería Sur")
        cliente = self.db.clientes.find_one({"email": "taller@x.com"})
        self.assertEqual((cliente["tipo"], cliente["empresa"], cliente["estado_cliente"]), ("B2B", "Gomería Sur", "MAYORISTA"))
        self.assertNotIn("solicitud_mayorista", cliente)
        self._tipo("B2C")
        cliente = self.db.clientes.find_one({"email": "taller@x.com"})
        self.assertEqual((cliente["tipo"], cliente["lista_precio"], cliente["estado_cliente"]), ("B2C", "MINORISTA", "ACTIVO"))

    def test_respeta_estado_moroso(self):
        self._cliente(estado_cliente="MOROSO")
        self.assertEqual(self._tipo("B2B")["estado_cliente"], "MOROSO")

    def test_tipo_invalido_y_admin(self):
        self._cliente()
        with self.assertRaises(HTTPException) as error:
            self._tipo("XYZ")
        self.assertEqual(error.exception.status_code, 400)
        self.db.clientes.insert_one({"email": "otro@x.com", "rol": "ADMIN"})
        with patch.object(clientes_routes, "db", self.db), self.assertRaises(HTTPException) as error:
            clientes_routes.cambiar_tipo_cliente("otro@x.com", clientes_routes.CambioTipoCliente(tipo="B2B"), ADMIN)
        self.assertEqual(error.exception.status_code, 403)

    def test_rechazar_solicitud(self):
        self._cliente(solicitud_mayorista={"estado": "PENDIENTE"})
        with patch.object(clientes_routes, "db", self.db), patch.object(clientes_routes.auditoria_service, "registrar"):
            clientes_routes.rechazar_solicitud_mayorista(
                "taller@x.com", clientes_routes.RechazoSolicitud(nota="No es comercio"), ADMIN)
            with self.assertRaises(HTTPException) as error:
                clientes_routes.rechazar_solicitud_mayorista("taller@x.com", clientes_routes.RechazoSolicitud(), ADMIN)
            self.assertEqual(error.exception.status_code, 409)
        cliente = self.db.clientes.find_one({"email": "taller@x.com"})
        self.assertEqual(cliente["solicitud_mayorista"]["estado"], "RECHAZADA")
        self.assertEqual(cliente["tipo"], "B2C")

    def test_lista_de_gestion_muestra_la_solicitud(self):
        self._cliente(solicitud_mayorista={"estado": "PENDIENTE", "empresa": "Taller Juan", "fecha": AHORA})
        with patch.object(clientes_routes, "db", self.db):
            fila = clientes_routes.listar_clientes_gestion()["clientes"][0]
        self.assertEqual(fila["solicitud_mayorista"]["estado"], "PENDIENTE")
        self.assertEqual(fila["solicitud_mayorista"]["empresa"], "Taller Juan")

    def test_registro_con_taller_queda_como_solicitud(self):
        with patch.object(auth_routes, "db", self.db):
            auth_routes.registro(Cliente(nombre="Juan Taller", email="Nuevo@X.com", telefono="2494318727",
                                         password="una-clave-larga-123", solicita_mayorista=True,
                                         empresa_solicitada="Taller Juan", cuit_solicitado="20287598956",
                                         tipo="B2B", lista_precio="MAYORISTA"))
            auth_routes.registro(Cliente(nombre="Ana", email="ana@x.com", telefono="2494318727",
                                         password="una-clave-larga-123"))
        nuevo = self.db.clientes.find_one({"email": "nuevo@x.com"})
        self.assertEqual(nuevo["tipo"], "B2C")
        self.assertEqual(nuevo["lista_precio"], "MINORISTA")
        self.assertEqual(nuevo["solicitud_mayorista"]["estado"], "PENDIENTE")
        self.assertEqual(nuevo["solicitud_mayorista"]["empresa"], "Taller Juan")
        self.assertNotIn("solicita_mayorista", nuevo)
        self.assertNotIn("solicitud_mayorista", self.db.clientes.find_one({"email": "ana@x.com"}))


if __name__ == "__main__":
    unittest.main()
