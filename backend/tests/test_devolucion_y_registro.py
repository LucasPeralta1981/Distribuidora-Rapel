"""QA 29/12: devolución de pedidos pagados, registro validado y campos internos ocultos.

Base en memoria (tests/memoria_db.py): no se conectan a Mongo ni a Mercado Pago.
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

from fastapi import HTTPException  # noqa: E402

import main  # noqa: E402,F401
import routes.admin as admin_routes  # noqa: E402
import routes.auth as auth_routes  # noqa: E402
import routes.carrito as carrito_routes  # noqa: E402
import services.cupon_service as cupon_service  # noqa: E402
import routes.pedidos as pedido_routes  # noqa: E402
import services.pedido_service as pedido_service  # noqa: E402
import services.stock_service as stock_service  # noqa: E402
from models.cliente import Cliente  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402

ADMIN = {"email": "admin@x.com", "rol": "ADMIN"}


class DevolucionPedidoPagado(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()
        self.db.productos.insert_one({"codigo": "P1", "stock": 0, "a_pedido": True})
        r = self.db.pedidos.insert_one({
            "estado": "PENDIENTE", "estado_pago": "APROBADO", "total": 7600, "medio_pago": "EFECTIVO",
            "cliente_email": "c@x.com", "items": [{"codigo": "P1", "cantidad": 1}],
        })
        self.pid = str(r.inserted_id)
        self.db.productos.update_one({"codigo": "P1"}, {"$inc": {"stock": -1}})

    def _devolver(self, **kw):
        datos = admin_routes.DevolverPedido(**({"motivo": "Cliente devolvió el producto"} | kw))
        with patch.object(admin_routes, "db", self.db), patch.object(pedido_service, "db", self.db), \
                patch.object(stock_service, "db", self.db):
            return admin_routes.devolver_pedido(self.pid, datos, ADMIN)

    def test_devuelve_y_repone_stock(self):
        resultado = self._devolver()
        pedido = self.db.pedidos.find_one({})
        self.assertEqual(resultado["estado_pago"], "DEVUELTO")
        self.assertEqual(pedido["estado"], "CANCELADO")
        self.assertEqual(pedido["devolucion"]["monto"], 7600)
        self.assertEqual(self.db.productos.find_one({"codigo": "P1"})["stock"], 0)

    def test_es_idempotente(self):
        self._devolver()
        otra = self._devolver()
        self.assertTrue(otra["ya_devuelto"])
        self.assertEqual(self.db.productos.find_one({"codigo": "P1"})["stock"], 0)

    def test_sin_reponer_stock_y_cancelar_luego_no_suma(self):
        self._devolver(devolver_stock=False)
        self.assertEqual(self.db.productos.find_one({"codigo": "P1"})["stock"], -1)
        with patch.object(admin_routes, "db", self.db), patch.object(pedido_service, "db", self.db), \
                patch.object(stock_service, "db", self.db):
            admin_routes.cancelar_pedido(self.pid)
        self.assertEqual(self.db.productos.find_one({"codigo": "P1"})["stock"], -1)

    def test_exige_motivo(self):
        with self.assertRaises(HTTPException) as error:
            self._devolver(motivo="no")
        self.assertEqual(error.exception.status_code, 400)

    def test_pedido_no_pagado_se_cancela_no_se_devuelve(self):
        self.db.pedidos.update_one({}, {"$set": {"estado_pago": "PENDIENTE"}})
        with self.assertRaises(HTTPException) as error:
            self._devolver()
        self.assertEqual(error.exception.status_code, 409)

    def test_avisa_mercado_pago_y_nota_de_credito(self):
        self.db.pedidos.update_one({}, {"$set": {"medio_pago": "MERCADOPAGO"}})
        self.db.facturas.insert_one({"pedido_id": self.pid, "cae": "123"})
        avisos = " ".join(self._devolver()["avisos"])
        self.assertIn("Mercado Pago", avisos)
        self.assertIn("nota de crédito", avisos)

    def test_dashboard_no_cuenta_devueltos(self):
        self._devolver()
        with patch.object(admin_routes, "db", self.db):
            datos = admin_routes.dashboard_admin()
        self.assertEqual(datos["facturacion"], 0)


class RegistroValidado(unittest.TestCase):
    def _registrar(self, **kw):
        database = BaseMemoria()
        datos = {"nombre": "Cliente", "email": "c@x.com", "telefono": "2494000000",
                 "password": "contraseña-larga"} | kw
        with patch.object(auth_routes, "db", database):
            return auth_routes.registro(Cliente(**datos)), database

    def test_registro_valido(self):
        resultado, database = self._registrar()
        self.assertTrue(resultado["ok"])
        self.assertEqual(database.clientes.find_one({})["tipo"], "B2C")

    def test_rechaza_email_invalido(self):
        with self.assertRaises(HTTPException) as error:
            self._registrar(email="no-es-un-email")
        self.assertEqual(error.exception.status_code, 400)

    def test_rechaza_password_corta(self):
        with self.assertRaises(HTTPException) as error:
            self._registrar(password="123456")
        self.assertEqual(error.exception.status_code, 400)
        self.assertIn("12", error.exception.detail)


class CuponRecalculado(unittest.TestCase):
    def test_descuento_sigue_la_cantidad(self):
        database = BaseMemoria()
        database.productos.insert_one({"codigo": "P1", "precio": 1000, "stock": 0, "a_pedido": True})
        database.carritos.insert_one({"cliente_email": "c@x.com", "cupon": "DESC10", "descuento": 300,
                                      "items": [{"codigo": "P1", "cantidad": 1, "precio": 1000, "subtotal": 1000}]})
        cupon = {"codigo": "DESC10", "tipo": "PORCENTAJE", "valor": 10, "activo": True}
        usuario = {"email": "c@x.com", "rol": "CLIENTE", "tipo": "B2C"}
        with patch.object(carrito_routes, "db", database), \
                patch.object(cupon_service, "validar_cupon", return_value=cupon):
            carrito = carrito_routes.ver_carrito("c@x.com", usuario)
        self.assertEqual(carrito["total"], 1000)
        self.assertEqual(carrito["descuento"], 100)


class CamposInternosOcultos(unittest.TestCase):
    def test_cliente_no_ve_notas_internas(self):
        pedido = {"total": 1, "nota_pago": "interna", "aviso_venta_detalle": {"admin": True},
                  "aviso_venta_enviado": True, "pago_registrado_por": "admin@x.com", "devolucion": {"por": "a"}}
        vista = pedido_routes.vista_cliente(dict(pedido), {"rol": "CLIENTE"})
        for campo in ("nota_pago", "aviso_venta_detalle", "aviso_venta_enviado", "pago_registrado_por", "devolucion"):
            self.assertNotIn(campo, vista)
        self.assertEqual(pedido_routes.vista_cliente(dict(pedido), ADMIN)["nota_pago"], "interna")


if __name__ == "__main__":
    unittest.main()
