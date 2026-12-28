"""Pedir a proveedor: orden de compra armada desde un pedido de cliente.

Base en memoria (tests/memoria_db.py): no se conecta a Mongo.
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
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import routes.catalogo_proveedores as catalogo_routes  # noqa: E402
import routes.compras as compras  # noqa: E402
from services.security_service import verificar_admin  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402


def base():
    database = BaseMemoria()
    impo = database.proveedores.insert_one({"empresa": "Impotools", "telefono": "249 15 431-8727", "activo": True}).inserted_id
    otro = database.proveedores.insert_one({"empresa": "Ferretera Sur", "telefono": "", "activo": True}).inserted_id
    database.productos.insert_many([
        {"codigo": "A1", "nombre": "Amoladora", "stock": -2, "a_pedido": True, "activo": True},
        {"codigo": "B2", "nombre": "Disco", "stock": 10, "activo": True},
        {"codigo": "C3", "nombre": "Taladro", "stock": -1, "a_pedido": True, "activo": True,
         "proveedor": "Ferretera Sur", "precio_costo": 900},
    ])
    database.ofertas_proveedor.insert_many([
        {"producto_codigo": "A1", "proveedor_id": str(impo), "sku_proveedor": "IMP-A1", "costo": 1000,
         "disponibilidad": "DISPONIBLE", "activo": True},
        {"producto_codigo": "A1", "proveedor_id": str(otro), "sku_proveedor": "FS-A1", "costo": 800,
         "disponibilidad": "SIN_STOCK", "activo": True},
        {"producto_codigo": "A1", "proveedor_id": str(otro), "sku_proveedor": "VIEJA", "costo": 10,
         "activo": False},
    ])
    pedido = database.pedidos.insert_one({
        "estado": "PAGADO", "estado_pago": "APROBADO", "cliente_email": "c@x.com", "total": 5000,
        "items": [
            {"codigo": "A1", "sku": "A1", "nombre": "Amoladora", "cantidad": 3, "precio_unitario": 1500, "subtotal": 4500},
            {"codigo": "B2", "sku": "B2", "nombre": "Disco", "cantidad": 1, "precio_unitario": 500, "subtotal": 500},
            {"codigo": "C3", "sku": "C3", "nombre": "Taladro", "cantidad": 1, "precio_unitario": 0, "subtotal": 0},
        ],
    }).inserted_id
    return database, str(pedido), str(impo), str(otro)


class FuncionesPuras(unittest.TestCase):
    def test_faltante_sugerido(self):
        f = compras.faltante_sugerido
        self.assertEqual(f(3, {"stock": -2}), 2)
        self.assertEqual(f(1, {"stock": -5}), 1)
        self.assertEqual(f(3, {"stock": 4}), 0)
        self.assertEqual(f(3, {"stock": -2}, en_camino=2), 0)
        self.assertEqual(f(3, None), 3)
        self.assertEqual(f(2, {"a_pedido": True}), 2)
        self.assertEqual(f(0, {"stock": -2}), 0)

    def test_elegir_oferta_prefiere_mas_barata_disponible(self):
        ofertas = [
            {"oferta_id": "1", "costo": 1000, "disponibilidad": "DISPONIBLE"},
            {"oferta_id": "2", "costo": 800, "disponibilidad": "SIN_STOCK"},
            {"oferta_id": "3", "costo": 1200, "disponibilidad": "DESCONOCIDO"},
        ]
        self.assertEqual(compras.elegir_oferta(ofertas)["oferta_id"], "1")
        sin_stock = [{"oferta_id": "2", "costo": 800, "disponibilidad": "SIN_STOCK"},
                     {"oferta_id": "4", "costo": 900, "stock": 0}]
        self.assertEqual(compras.elegir_oferta(sin_stock)["oferta_id"], "2")
        self.assertIsNone(compras.elegir_oferta([]))


class PedirAProveedor(unittest.TestCase):
    def setUp(self):
        self.db, self.pedido_id, self.impo, self.otro = base()
        self.parches = [patch.object(compras, "db", self.db), patch.object(catalogo_routes, "db", self.db)]
        for p in self.parches:
            p.start()

    def tearDown(self):
        for p in self.parches:
            p.stop()

    def test_sugerencia_arma_renglones_y_preselecciona(self):
        r = compras.sugerencia_orden_desde_pedido(self.pedido_id)
        por_codigo = {x["codigo"]: x for x in r["renglones"]}
        a1 = por_codigo["A1"]
        self.assertTrue(a1["necesita_pedir"])
        self.assertEqual(a1["cantidad_sugerida"], 2)
        self.assertEqual(len(a1["ofertas"]), 2)  # la inactiva no aparece
        elegida = next(o for o in a1["ofertas"] if o["oferta_id"] == a1["oferta_elegida"])
        self.assertEqual(elegida["sku_proveedor"], "IMP-A1")  # la de 800 no tiene stock
        self.assertEqual(elegida["proveedor_nombre"], "Impotools")
        self.assertEqual(elegida["proveedor_telefono"], "249 15 431-8727")
        self.assertFalse(por_codigo["B2"]["necesita_pedir"])
        c3 = por_codigo["C3"]
        self.assertTrue(c3["ofertas"][0]["desde_ficha"])
        self.assertEqual(c3["ofertas"][0]["proveedor_id"], self.otro)
        self.assertEqual(c3["ofertas"][0]["costo"], 900)
        self.assertEqual(r["ordenes"], [])

    def test_sugerencia_pedido_inexistente(self):
        with self.assertRaises(HTTPException) as ctx:
            compras.sugerencia_orden_desde_pedido("no-es-id")
        self.assertEqual(ctx.exception.status_code, 404)

    def _crear(self):
        return compras.crear_ordenes(compras.CrearOrdenesCompra(ordenes=[
            {"pedido_id": self.pedido_id, "proveedor_id": self.impo, "nota": "Urgente",
             "items": [{"codigo": "A1", "nombre": "Amoladora", "sku_proveedor": "IMP-A1", "cantidad": 2, "costo_unitario": 1000}]},
            {"pedido_id": self.pedido_id, "proveedor_id": self.otro,
             "items": [{"codigo": "C3", "cantidad": 1}]},
        ]))

    def test_crear_ordenes_no_toca_stock_y_marca_pedido(self):
        r = self._crear()
        self.assertEqual([o["numero"] for o in r["ordenes"]], ["OC-00001", "OC-00002"])
        primera = r["ordenes"][0]
        self.assertEqual(primera["estado"], "PEDIDA")
        self.assertEqual(primera["proveedor"], "Impotools")
        self.assertEqual(primera["telefono"], "249 15 431-8727")
        self.assertEqual(primera["total"], 2000)
        self.assertEqual(primera["items"][0]["subtotal"], 2000)
        self.assertEqual(r["ordenes"][1]["items"][0]["subtotal"], None)
        self.assertEqual(self.db.productos.find_one({"codigo": "A1"})["stock"], -2)
        pedido = self.db.pedidos.find_one({})
        self.assertTrue(pedido["pedido_a_proveedor"])
        self.assertEqual(len(pedido["ordenes_compra"]), 2)
        self.assertEqual(pedido["ordenes_compra"][0]["numero"], "OC-00001")
        # Ahora lo pedido figura en camino y ya no se sugiere de nuevo.
        sugerencia = compras.sugerencia_orden_desde_pedido(self.pedido_id)
        a1 = next(x for x in sugerencia["renglones"] if x["codigo"] == "A1")
        self.assertEqual(a1["en_camino"], 2)
        self.assertEqual(a1["cantidad_sugerida"], 0)
        self.assertEqual(len(sugerencia["ordenes"]), 2)
        self.assertEqual(len(compras.listar_ordenes(pedido_id=self.pedido_id)), 2)

    def test_recibir_suma_stock_una_sola_vez(self):
        orden_id = self._crear()["ordenes"][0]["_id"]
        compras.recibir_orden(orden_id)
        self.assertEqual(self.db.productos.find_one({"codigo": "A1"})["stock"], 0)
        with self.assertRaises(HTTPException) as ctx:
            compras.recibir_orden(orden_id)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(self.db.productos.find_one({"codigo": "A1"})["stock"], 0)

    def test_anular_quita_marca_del_pedido(self):
        ordenes = self._crear()["ordenes"]
        compras.anular_orden(ordenes[0]["_id"])
        pedido = self.db.pedidos.find_one({})
        self.assertEqual([o["numero"] for o in pedido["ordenes_compra"]], ["OC-00002"])
        self.assertTrue(pedido["pedido_a_proveedor"])
        compras.anular_orden(ordenes[1]["_id"])
        self.assertFalse(self.db.pedidos.find_one({})["pedido_a_proveedor"])

    def test_proveedor_inexistente(self):
        with self.assertRaises(HTTPException):
            compras.crear_ordenes(compras.CrearOrdenesCompra(ordenes=[
                {"proveedor_id": "000000000000000000000000", "items": [{"codigo": "A1", "cantidad": 1}]}]))

    def test_compra_vieja_sigue_sumando_stock(self):
        compras.registrar_compra(compras.CrearCompra(proveedor="Impotools", items=[{"codigo": "B2", "cantidad": 5}]))
        self.assertEqual(self.db.productos.find_one({"codigo": "B2"})["stock"], 15)
        self.assertEqual(len(compras.listar_compras()), 1)

    def test_rutas_http_registradas_y_protegidas(self):
        cliente = TestClient(main.app)
        self.assertIn(cliente.get(f"/compras/pedido/{self.pedido_id}/sugerencia").status_code, (401, 403))
        main.app.dependency_overrides[verificar_admin] = lambda: {"rol": "ADMIN", "email": "a@x.com"}
        try:
            r = cliente.get(f"/compras/pedido/{self.pedido_id}/sugerencia")
            self.assertEqual(r.status_code, 200)
            r = cliente.post("/compras/ordenes", json={"ordenes": [
                {"pedido_id": self.pedido_id, "proveedor_id": self.impo,
                 "items": [{"codigo": "A1", "cantidad": 2, "costo_unitario": 1000}]}]})
            self.assertEqual(r.status_code, 201, r.text)
            self.assertEqual(cliente.get("/compras/ordenes").json()[0]["numero"], "OC-00001")
        finally:
            main.app.dependency_overrides.pop(verificar_admin, None)


if __name__ == "__main__":
    unittest.main()
