"""Pedidos pagados (Mercado Pago / transferencia aprobada) aparecen para preparar.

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

from bson import ObjectId  # noqa: E402
from fastapi import HTTPException  # noqa: E402

import main  # noqa: E402,F401
import routes.admin as admin_routes  # noqa: E402
import routes.pedidos as pedido_routes  # noqa: E402
import services.pedido_service as pedido_service  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402


def base():
    database = BaseMemoria()
    ids = {}
    for estado, pago in [("PENDIENTE", "PENDIENTE"), ("PAGADO", "APROBADO"), ("PREPARANDO", "APROBADO"),
                         ("DESPACHADO", "APROBADO"), ("CANCELADO", "PENDIENTE"), ("RECHAZADO", "RECHAZADO")]:
        resultado = database.pedidos.insert_one({"estado": estado, "estado_pago": pago, "total": 484,
                                                  "cliente_email": "c@x.com", "items": []})
        ids[estado] = str(resultado.inserted_id)
    return database, ids


class PedidosPagadosParaPreparar(unittest.TestCase):
    def setUp(self):
        self.db, self.ids = base()

    def test_pendientes_incluye_pagados(self):
        with patch.object(admin_routes, "db", self.db):
            estados = sorted(p["estado"] for p in admin_routes.pedidos_pendientes())
            alias = sorted(p["estado"] for p in admin_routes.pedidos_para_preparar())
        self.assertEqual(estados, ["PAGADO", "PENDIENTE"])
        self.assertEqual(alias, estados)

    def test_dashboard_cuenta_pagados_como_pendientes(self):
        self.db.productos.insert_one({"codigo": "P1", "stock": 5, "stock_minimo": 1})
        with patch.object(admin_routes, "db", self.db):
            datos = admin_routes.dashboard_admin()
        self.assertEqual(datos["pedidos_pendientes"], 2)
        self.assertEqual(datos["pedidos_pagados"], 3)

    def test_webhook_marca_pagado_y_aparece_en_pendientes(self):
        nuevo = str(self.db.pedidos.insert_one({"estado": "PENDIENTE", "estado_pago": "PENDIENTE",
                                                 "total": 100, "items": []}).inserted_id)
        with patch.object(pedido_service, "db", self.db), patch.object(admin_routes, "db", self.db):
            self.assertTrue(pedido_service.marcar_pagado(nuevo))
            ids = {p["_id"] for p in admin_routes.pedidos_pendientes()}
        self.assertIn(nuevo, ids)

    def test_pagado_pasa_a_preparando_por_ambas_rutas(self):
        pagado = self.ids["PAGADO"]
        with patch.object(admin_routes, "db", self.db):
            self.assertEqual(admin_routes.preparar_pedido(pagado)["estado"], "PREPARANDO")
            self.assertNotIn(pagado, {p["_id"] for p in admin_routes.pedidos_pendientes()})
            self.assertIn(pagado, {p["_id"] for p in admin_routes.pedidos_preparando()})

        otro = str(self.db.pedidos.insert_one({"estado": "PAGADO", "estado_pago": "APROBADO"}).inserted_id)
        with patch.object(pedido_routes, "db", self.db):
            self.assertEqual(pedido_routes.cambiar_estado(otro, "preparando", {})["estado"], "PREPARANDO")
            otro2 = str(self.db.pedidos.insert_one({"estado": "PAGADO", "estado_pago": "APROBADO"}).inserted_id)
            self.assertEqual(pedido_routes.preparar_pedido(otro2, {})["estado"], "PREPARANDO")
        self.assertEqual(self.db.pedidos.find_one({"_id": ObjectId(otro)})["estado"], "PREPARANDO")

    def test_pagado_no_se_cancela_sin_devolver_el_dinero(self):
        # Regla existente: un pedido con pago aprobado no se cancela desde el panel.
        pagado = self.ids["PAGADO"]
        with patch.object(admin_routes, "db", self.db), patch.object(admin_routes, "devolver_stock_pedido") as devolver:
            with self.assertRaises(HTTPException) as error:
                admin_routes.cancelar_pedido(pagado)
        self.assertEqual(error.exception.status_code, 409)
        devolver.assert_not_called()
        self.assertEqual(self.db.pedidos.find_one({"_id": ObjectId(pagado)})["estado"], "PAGADO")


if __name__ == "__main__":
    unittest.main()
