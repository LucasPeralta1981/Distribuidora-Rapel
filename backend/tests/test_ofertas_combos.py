"""Opciones de compra (combos) en las Ofertas del día.

Base en memoria (tests/memoria_db.py): no se conecta a Mongo ni a Mercado Pago.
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
import routes.carrito as carrito_routes  # noqa: E402
import routes.ofertas as ofertas_routes  # noqa: E402
import routes.pedidos as pedido_routes  # noqa: E402
import routes.pagos as pagos_routes  # noqa: E402
import services.stock_service as stock_service  # noqa: E402
from models.carrito import AgregarCarrito  # noqa: E402
from models.crear_pedido import CrearPedido  # noqa: E402
from services import combo_service, seguridad_service  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402

CLIENTE = {"email": "c@x.com", "rol": "CLIENTE", "activo": True, "tipo": "B2C"}
ADMIN = {"email": "admin@rapel.test", "rol": "ADMIN", "activo": True, "tipo": "B2C"}
HOY = "2026-12-28"


def base():
    database = BaseMemoria()
    database.productos.insert_one({"codigo": "L60337", "sku": "L60337", "nombre": "Shell Gadus S2 V220 2 x 18 kg",
                                   "marca": "Shell", "categoria": "Grasas", "precio": 340000, "stock": 0,
                                   "a_pedido": True, "activo": True, "venta_habilitada": False,
                                   "solo_consulta": True})
    database.productos.insert_one({"codigo": "EGGN4001", "sku": "EGGN4001", "nombre": "Pistola De Engrase",
                                   "marca": "EMTOP", "precio": 36230, "stock": 3, "activo": True})
    database.productos.insert_one({"codigo": "EMHY1A16", "nombre": "Balde De Engrase 16Kg", "marca": "EMTOP",
                                   "precio": 185710, "stock": 1, "activo": True})
    database.productos.insert_one({"codigo": "BAJA", "nombre": "Dado de baja", "precio": 10, "stock": 5,
                                   "activo": False})
    database.clientes.insert_one({"email": "c@x.com", "nombre": "Carla", "rol": "CLIENTE", "activo": True})
    oferta_id = database.ofertas.insert_one({
        "titulo": "GRASA SHELL GADUS S2 V220 2 · BALDE 18 KG", "activa": True, "desde": None,
        "hasta": "2026-12-31", "orden": 0, "imagen": b"x",
    }).inserted_id
    return database, str(oferta_id)


OPCIONES = [
    {"nombre": "Sólo la grasa", "items": [{"codigo": "L60337", "cantidad": 1}], "precio": 349900},
    {"nombre": "Combo 1: grasa + pistola", "precio": 379900,
     "items": [{"codigo": "L60337", "cantidad": 1}, {"codigo": "EGGN4001", "cantidad": 1}]},
    {"nombre": "Combo 2: grasa + balde de engrase 16 kg", "precio": 519900, "hasta": "2026-12-31",
     "items": [{"codigo": "L60337", "cantidad": 1}, {"codigo": "EMHY1A16", "cantidad": 1}]},
]


class Combos(unittest.TestCase):
    def setUp(self):
        seguridad_service.CHECKOUT_POR_USUARIO.limpiar()
        self.db, self.oferta_id = base()
        self.parches = [
            patch.object(ofertas_routes, "db", self.db),
            patch.object(carrito_routes, "db", self.db),
            patch.object(pedido_routes, "db", self.db),
            patch.object(stock_service, "db", self.db),
            patch.object(combo_service, "hoy_argentina", return_value=HOY),
            patch.object(ofertas_routes, "hoy_argentina", return_value=HOY),
        ]
        for p in self.parches:
            p.start()

    def tearDown(self):
        for p in self.parches:
            p.stop()

    # ---------- admin ----------

    def guardar(self, opciones=OPCIONES):
        datos = ofertas_routes.OpcionesCompra(opciones=opciones)
        return ofertas_routes.guardar_opciones_compra(self.oferta_id, datos, ADMIN)

    def opcion(self, indice):
        return self.db.ofertas.find_one({})["opciones"][indice]

    def test_admin_guarda_opciones_y_valida_productos(self):
        r = self.guardar()
        opciones = r["oferta"]["opciones"]
        self.assertEqual([o["nombre"] for o in opciones], [o["nombre"] for o in OPCIONES])
        self.assertEqual(opciones[1]["items"][1]["nombre"], "Pistola De Engrase")
        self.assertTrue(opciones[0]["items"][0]["solo_consulta"])

        for malas, texto in [
            ([{"nombre": "X", "items": [{"codigo": "NOEXISTE"}], "precio": 10}], "no existe"),
            ([{"nombre": "X", "items": [{"codigo": "BAJA"}], "precio": 10}], "dado de baja"),
            ([{"nombre": "X", "items": [], "precio": 10}], "no tiene productos"),
            ([{"nombre": "X", "items": [{"codigo": "EGGN4001"}], "precio": 0}], "precio"),
            ([{"nombre": "", "items": [{"codigo": "EGGN4001"}], "precio": 5}], "nombre"),
            ([{"nombre": "X", "items": [{"codigo": "EGGN4001"}], "precio": 5, "hasta": "31/12"}], "AAAA-MM-DD"),
        ]:
            with self.assertRaises(HTTPException) as ctx:
                self.guardar(malas)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn(texto, ctx.exception.detail)

    def test_ids_de_opciones_se_conservan_al_editar(self):
        self.guardar()
        ids = [o["id"] for o in self.db.ofertas.find_one({})["opciones"]]
        editadas = [dict(o, id=i) for o, i in zip(OPCIONES, ids)]
        editadas[1]["precio"] = 375000
        self.guardar(editadas)
        self.assertEqual([o["id"] for o in self.db.ofertas.find_one({})["opciones"]], ids)

    def test_publico_lista_opciones_vigentes(self):
        opciones = OPCIONES[:2] + [dict(OPCIONES[2], hasta="2026-12-01")]
        self.guardar(opciones)
        publicas = ofertas_routes.listar_ofertas_publicas()[0]["opciones"]
        self.assertEqual([o["precio"] for o in publicas], [349900, 379900])  # la vencida no aparece
        self.assertEqual(publicas[1]["items"][1]["codigo"], "EGGN4001")
        self.assertNotIn("stock", str(publicas))

    # ---------- carrito ----------

    def agregar(self, indice, cantidad=1):
        op = self.opcion(indice)
        datos = carrito_routes.AgregarCombo(cliente_email="c@x.com", oferta_id=self.oferta_id,
                                            opcion_id=op["id"], cantidad=cantidad)
        return carrito_routes.agregar_combo(datos, CLIENTE)

    def test_combo_con_producto_solo_consulta_entra_como_una_linea(self):
        self.guardar()
        self.agregar(1)
        self.agregar(1)  # mismo combo: suma cantidad
        carrito = carrito_routes.ver_carrito("c@x.com", CLIENTE)
        self.assertEqual(len(carrito["items"]), 1)
        linea = carrito["items"][0]
        self.assertEqual(linea["tipo"], "combo")
        self.assertEqual(linea["cantidad"], 2)
        self.assertEqual(linea["subtotal"], 759800)
        self.assertEqual([c["codigo"] for c in linea["componentes"]], ["L60337", "EGGN4001"])
        self.assertEqual(carrito["total"], 759800)

    def test_regla_general_sigue_aceite_suelto_no_se_vende(self):
        with self.assertRaises(HTTPException) as ctx:
            carrito_routes.agregar_producto(
                AgregarCarrito(cliente_email="c@x.com", codigo_producto="L60337", cantidad=1), CLIENTE)
        self.assertEqual(ctx.exception.status_code, 409)

    def test_precio_del_cliente_se_ignora(self):
        self.guardar()
        op = self.opcion(1)
        self.db.carritos.insert_one({"cliente_email": "c@x.com", "items": [{
            "tipo": "combo", "codigo": combo_service.codigo_linea(self.oferta_id, op["id"]),
            "precio": 1, "subtotal": 1, "cantidad": 1}]})
        self.assertEqual(carrito_routes.ver_carrito("c@x.com", CLIENTE)["total"], 379900)
        r = self.crear_pedido()
        self.assertEqual(r["total"], 379900)

    def test_stock_insuficiente_en_componente(self):
        self.guardar()
        with self.assertRaises(HTTPException) as ctx:
            self.agregar(2, cantidad=2)  # balde: stock 1, no es a pedido
        self.assertIn("Stock insuficiente", ctx.exception.detail)

    def test_cambiar_cantidad_y_quitar_combo(self):
        self.guardar()
        self.agregar(1)
        codigo = combo_service.codigo_linea(self.oferta_id, self.opcion(1)["id"])
        r = carrito_routes.actualizar_cantidad("c@x.com", codigo, carrito_routes.ActualizarCantidad(cantidad=3),
                                               CLIENTE)
        self.assertEqual(r["carrito"]["total"], 379900 * 3)
        with self.assertRaises(HTTPException):
            carrito_routes.actualizar_cantidad("c@x.com", codigo, carrito_routes.ActualizarCantidad(cantidad=4),
                                               CLIENTE)  # pistola: stock 3
        carrito_routes.eliminar_item("c@x.com", codigo, CLIENTE)
        self.assertEqual(self.db.carritos.find_one({})["items"], [])

    # ---------- vencida / borrada ----------

    def test_opcion_vencida_o_borrada_no_se_compra(self):
        self.guardar()
        self.agregar(2)
        opciones = self.db.ofertas.find_one({})["opciones"]
        opciones[2]["hasta"] = "2026-12-27"
        self.db.ofertas.update_one({}, {"$set": {"opciones": opciones}})
        carrito = carrito_routes.ver_carrito("c@x.com", CLIENTE)
        self.assertTrue(carrito["items"][0]["no_disponible"])
        self.assertIn("venció el 27/12/2026", carrito["items"][0]["mensaje"])
        self.assertEqual(carrito["total"], 0)
        with self.assertRaises(HTTPException) as ctx:
            self.crear_pedido()
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("venció", ctx.exception.detail)

        self.db.ofertas.delete_one({})
        with self.assertRaises(HTTPException) as ctx:
            self.agregar_por_ids(self.oferta_id, opciones[1]["id"])
        self.assertIn("ya no existe", ctx.exception.detail)

    def test_oferta_oculta_no_se_compra(self):
        self.guardar()
        self.db.ofertas.update_one({}, {"$set": {"activa": False}})
        with self.assertRaises(HTTPException) as ctx:
            self.agregar(0)
        self.assertIn("ya no está vigente", ctx.exception.detail)

    def agregar_por_ids(self, oferta_id, opcion_id):
        datos = carrito_routes.AgregarCombo(cliente_email="c@x.com", oferta_id=oferta_id, opcion_id=opcion_id)
        return carrito_routes.agregar_combo(datos, CLIENTE)

    # ---------- pedido ----------

    def crear_pedido(self, medio="EFECTIVO"):
        return pedido_routes.crear_desde_carrito(CrearPedido(cliente_email="c@x.com", medio_pago=medio), CLIENTE)

    def test_pedido_guarda_combo_y_renglones_por_producto(self):
        self.guardar()
        self.agregar(1, cantidad=2)
        self.db.productos.insert_one({"codigo": "P1", "nombre": "Taladro", "precio": 1000, "stock": 5,
                                      "activo": True})
        carrito_routes.agregar_producto(AgregarCarrito(cliente_email="c@x.com", codigo_producto="P1", cantidad=1),
                                        CLIENTE)
        r = self.crear_pedido()
        self.assertEqual(r["total"], 379900 * 2 + 1000)
        pedido = self.db.pedidos.find_one({})
        self.assertEqual(pedido["combos"][0]["nombre"], "Combo 1: grasa + pistola")
        self.assertEqual(pedido["combos"][0]["subtotal"], 759800)
        self.assertEqual([i["codigo"] for i in pedido["combos"][0]["items"]], ["L60337", "EGGN4001"])
        renglones = [i for i in pedido["items"] if i.get("combo")]
        self.assertEqual([(i["codigo"], i["cantidad"]) for i in renglones], [("L60337", 2), ("EGGN4001", 2)])
        self.assertAlmostEqual(sum(i["subtotal"] for i in renglones), 759800, places=2)
        self.assertAlmostEqual(pedido["subtotal"], 760800, places=2)
        # Stock: la grasa es a pedido (queda negativo = pedir a proveedor), la pistola descuenta.
        self.assertEqual(self.db.productos.find_one({"codigo": "L60337"})["stock"], -2)
        self.assertEqual(self.db.productos.find_one({"codigo": "EGGN4001"})["stock"], 1)
        self.assertIsNone(self.db.carritos.find_one({}))

    def test_mercado_pago_cobra_el_total_del_pedido(self):
        self.guardar()
        self.agregar(2)
        r = self.crear_pedido()
        pedido = self.db.pedidos.find_one({})
        self.assertEqual(pedido["total"], 519900)
        with patch.object(pagos_routes, "db", self.db), \
                patch.object(pagos_routes, "mp_configurado", return_value=True), \
                patch.object(pagos_routes, "crear_preferencia",
                             return_value={"id": "pref", "init_point": "https://mp"}) as pref:
            try:
                pagos_routes.crear_link_pago(r["pedido_id"], CLIENTE)
            except Exception:  # lo que pase después de crear la preferencia no importa acá
                pass
        self.assertEqual(round(pref.call_args.args[1], 2), 519900)

    def test_reparto_exacto_en_centavos(self):
        renglones = combo_service._repartir(100, [1, 1, 1])
        self.assertEqual(sum(renglones), 100)
        self.assertEqual(sorted(renglones), [33, 33, 34])


if __name__ == "__main__":
    unittest.main()
