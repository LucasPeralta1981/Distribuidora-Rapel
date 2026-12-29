"""QA del panel admin (29/12/2026): estados de pedido, pago manual, stock crítico,
aprobación mayorista y edición de productos ocultos.

Base en memoria (tests/memoria_db.py): no se conectan a Mongo, ARCA ni SMTP.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault(
    "MONGO_URI", "mongodb://127.0.0.1:27017/?connectTimeoutMS=100&serverSelectionTimeoutMS=100"
)
os.environ.setdefault("MONGO_DB_NAME", "rapel_test_unit")
os.environ.setdefault("JWT_SECRET", "backend-tests-only-jwt-secret")
# Mismos valores que test_backend.py: este archivo se importa antes (orden alfabético)
# y la configuración de Mercado Pago se lee al importar la app.
os.environ.setdefault("MERCADOPAGO_ACCESS_TOKEN", "TEST-0000000000000000")
os.environ.setdefault("MERCADOPAGO_WEBHOOK_SECRET", "backend-tests-only-webhook-secret")
os.environ.setdefault("BACKEND_PUBLIC_URL", "https://backend.test.invalid")
os.environ.setdefault("FRONTEND_PUBLIC_URL", "https://frontend.test.invalid")

from bson import ObjectId  # noqa: E402
from fastapi import HTTPException  # noqa: E402

import main  # noqa: E402,F401
import routes.admin as admin_routes  # noqa: E402
import routes.clientes as clientes_routes  # noqa: E402
import routes.pedidos as pedido_routes  # noqa: E402
import routes.productos as producto_routes  # noqa: E402
import routes.reportes as reportes_routes  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402

ADMIN = {"email": "admin@rapel.test", "rol": "ADMIN"}


def _pedido(db, estado, pago="PENDIENTE"):
    return str(db.pedidos.insert_one({
        "estado": estado, "estado_pago": pago, "total": 100, "cliente_email": "c@x.com", "items": [],
    }).inserted_id)


class EstadosDePedido(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()

    def _estado(self, pedido_id):
        return self.db.pedidos.find_one({"_id": ObjectId(pedido_id)})["estado"]

    def test_cancelado_no_se_despacha_ni_se_prepara(self):
        cancelado = _pedido(self.db, "CANCELADO")
        with patch.object(admin_routes, "db", self.db):
            for funcion in (admin_routes.preparar_pedido, admin_routes.despachar_pedido, admin_routes.entregar_pedido):
                with self.assertRaises(HTTPException) as error:
                    funcion(cancelado, ADMIN)
                self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(self._estado(cancelado), "CANCELADO")

    def test_pedido_inexistente_da_404_e_id_invalido_400(self):
        with patch.object(admin_routes, "db", self.db):
            with self.assertRaises(HTTPException) as error:
                admin_routes.preparar_pedido(str(ObjectId()), ADMIN)
            self.assertEqual(error.exception.status_code, 404)
            with self.assertRaises(HTTPException) as error:
                admin_routes.despachar_pedido("xyz", ADMIN)
            self.assertEqual(error.exception.status_code, 400)

    def test_circuito_normal_y_sin_volver_atras(self):
        pedido = _pedido(self.db, "PAGADO", "APROBADO")
        with patch.object(admin_routes, "db", self.db):
            self.assertEqual(admin_routes.preparar_pedido(pedido, ADMIN)["estado"], "PREPARANDO")
            self.assertEqual(admin_routes.despachar_pedido(pedido, ADMIN)["estado"], "DESPACHADO")
            self.assertEqual(admin_routes.entregar_pedido(pedido, ADMIN)["estado"], "ENTREGADO")
            # Repetir el mismo paso no falla (doble clic).
            self.assertEqual(admin_routes.entregar_pedido(pedido, ADMIN)["estado"], "ENTREGADO")
            with self.assertRaises(HTTPException) as error:
                admin_routes.preparar_pedido(pedido, ADMIN)
            self.assertEqual(error.exception.status_code, 409)
        guardado = self.db.pedidos.find_one({"_id": ObjectId(pedido)})
        self.assertEqual(guardado["estado"], "ENTREGADO")
        self.assertIn("fecha_entregado", guardado)
        acciones = [fila for fila in self.db.auditoria.find({"entidad": "pedido", "accion": "estado"})]
        self.assertEqual(len(acciones), 3)

    def test_ruta_generica_corrige_hacia_atras_pero_no_revive_cancelados(self):
        pedido = _pedido(self.db, "DESPACHADO", "APROBADO")
        cancelado = _pedido(self.db, "CANCELADO")
        with patch.object(pedido_routes, "db", self.db):
            self.assertEqual(pedido_routes.cambiar_estado(pedido, "preparando", ADMIN)["estado"], "PREPARANDO")
            with self.assertRaises(HTTPException) as error:
                pedido_routes.cambiar_estado(cancelado, "ENTREGADO", ADMIN)
            self.assertEqual(error.exception.status_code, 409)
            with self.assertRaises(HTTPException):
                pedido_routes.despachar_pedido(cancelado, ADMIN)


class PagoManual(unittest.TestCase):
    def test_registrar_pago_pasa_pendiente_a_pagado(self):
        db = BaseMemoria()
        pendiente = _pedido(db, "PENDIENTE")
        preparando = _pedido(db, "PREPARANDO")
        with patch.object(admin_routes, "db", db), \
                patch.object(admin_routes, "crear_factura", return_value={"numero": 1}), \
                patch.object(admin_routes.aviso_venta_service, "enviar_aviso_venta"):
            for pedido_id in (pendiente, preparando):
                admin_routes.registrar_pago_manual(
                    pedido_id, admin_routes.RegistrarPago(medio="EFECTIVO", nota="Pagó en el local"), ADMIN
                )
        uno = db.pedidos.find_one({"_id": ObjectId(pendiente)})
        otro = db.pedidos.find_one({"_id": ObjectId(preparando)})
        self.assertEqual((uno["estado"], uno["estado_pago"]), ("PAGADO", "APROBADO"))
        self.assertEqual((otro["estado"], otro["estado_pago"]), ("PREPARANDO", "APROBADO"))


class StockCritico(unittest.TestCase):
    def test_solo_cuenta_productos_activos_con_minimo_cargado(self):
        db = BaseMemoria()
        db.productos.insert_one({"codigo": "A", "stock": 0, "stock_minimo": 0, "activo": True})  # a pedido
        db.productos.insert_one({"codigo": "B", "stock": 1, "stock_minimo": 3, "activo": True})  # crítico
        db.productos.insert_one({"codigo": "C", "stock": 9, "stock_minimo": 3, "activo": True})  # ok
        db.productos.insert_one({"codigo": "D", "stock": 0, "stock_minimo": 2, "activo": False})  # oculto
        with patch.object(admin_routes, "db", db):
            self.assertEqual(admin_routes.dashboard_admin()["stock_critico"], 1)
        with patch.object(reportes_routes, "db", db):
            self.assertEqual([p["codigo"] for p in reportes_routes.stock_critico()], ["B"])
            self.assertEqual(reportes_routes.inventario()["stock_critico"], 1)
            self.assertEqual(reportes_routes.dashboard()["productos"], 4)


class AprobacionMayorista(unittest.TestCase):
    def test_estado_mayorista_habilita_precio_mayorista(self):
        db = BaseMemoria()
        db.clientes.insert_one({"email": "taller@x.com", "rol": "CLIENTE", "tipo": "B2C",
                                "lista_precio": "MINORISTA", "activo": True})
        with patch.object(clientes_routes, "db", db):
            clientes_routes.cambiar_estado_cliente(
                "taller@x.com", clientes_routes.CambioEstadoCliente(estado="MAYORISTA"), ADMIN
            )
            cliente = db.clientes.find_one({"email": "taller@x.com"})
            self.assertEqual((cliente["tipo"], cliente["lista_precio"]), ("B2B", "MAYORISTA"))
            # Moroso no le saca el tipo (sigue siendo mayorista, sólo cambia el estado).
            clientes_routes.cambiar_estado_cliente(
                "taller@x.com", clientes_routes.CambioEstadoCliente(estado="MOROSO"), ADMIN
            )
            self.assertEqual(db.clientes.find_one({"email": "taller@x.com"})["tipo"], "B2B")


class EdicionProductoOculto(unittest.TestCase):
    def test_se_puede_editar_un_producto_oculto(self):
        db = BaseMemoria()
        db.productos.insert_one({"codigo": "OC1", "nombre": "Oculto", "activo": False, "descripcion": ""})
        with patch.object(producto_routes, "db", db):
            producto_routes.editar_producto(
                "OC1", producto_routes.EdicionProducto(descripcion="nueva"), ADMIN
            )
            with self.assertRaises(HTTPException) as error:
                producto_routes.editar_producto("NO-EXISTE", producto_routes.EdicionProducto(descripcion="x"), ADMIN)
        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(db.productos.find_one({"codigo": "OC1"})["descripcion"], "nueva")


if __name__ == "__main__":
    unittest.main()
