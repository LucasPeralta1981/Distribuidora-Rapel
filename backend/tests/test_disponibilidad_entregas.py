"""Plazos de entrega por proveedor, logística en el panel y "Disponible en la tienda".

Usan la base en memoria (tests/memoria_db.py): no se conectan a Mongo.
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
os.environ.setdefault("MERCADOPAGO_ACCESS_TOKEN", "TEST-0000000000000000")
os.environ.setdefault("MERCADOPAGO_WEBHOOK_SECRET", "backend-tests-only-webhook-secret")
os.environ.setdefault("BACKEND_PUBLIC_URL", "https://backend.test.invalid")
os.environ.setdefault("FRONTEND_PUBLIC_URL", "https://frontend.test.invalid")

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import routes.carrito as carrito_routes  # noqa: E402
import routes.logistica as logistica_routes  # noqa: E402
import routes.productos as producto_routes  # noqa: E402
import services.security_service as security_service  # noqa: E402
from services import auditoria_middleware  # noqa: E402
from services import entrega_service  # noqa: E402
from services.jwt_service import create_token  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402


def _p(codigo, proveedor, stock=0, **extra):
    base = {
        "codigo": codigo, "sku": codigo, "nombre": extra.pop("nombre", f"Artículo {codigo}"),
        "categoria": extra.pop("categoria", "Herramientas"), "tipo": "", "marca": extra.pop("marca", "EMTOP"),
        "proveedor": proveedor, "precio": 1000, "precio_base": 1000, "coeficiente": 1.0,
        "stock": stock, "activo": True, "venta_habilitada": True, "solo_consulta": False, "a_pedido": True,
    }
    base.update(extra)
    return base


def base():
    database = BaseMemoria()
    for doc in (
        _p("I1", "Impotools", nombre="Taladro EMTOP"),
        _p("I2", "IMPOTOOLS", stock=3, nombre="Amoladora EMTOP"),
        _p("P1", "Pichetto", marca="SKF", categoria="Repuestos", nombre="Rulemán"),
        _p("C1", "Matias Castelli", marca="Shell", categoria="Grasas", nombre="Grasa Gadus 1 kg"),
        _p("C2", "Matias Castelli", marca="Shell", categoria="Grasas", plazo_entrega="inmediato", nombre="Grasa Gadus 500 g"),
        _p("L1", "Shell", categoria="Lubricantes", venta_habilitada=False, solo_consulta=True, nombre="Aceite Helix"),
        _p("X1", "Desconocido", nombre="Artículo sin logística"),
        _p("H1", "Impotools", activo=False, nombre="Oculto EMTOP"),
    ):
        database.productos.insert_one(doc)
    database.clientes.insert_one({"email": "admin@rapel.test", "rol": "ADMIN", "activo": True})
    database.clientes.insert_one({"email": "cliente@rapel.test", "rol": "CLIENTE", "activo": True, "tipo": "B2C"})
    return database


class EntregaServiceTests(unittest.TestCase):
    config = entrega_service.obtener_config(BaseMemoria())

    def test_config_por_defecto_sin_escribir(self):
        database = BaseMemoria()
        config = entrega_service.obtener_config(database)
        self.assertFalse(config["guardada"])
        self.assertEqual(database.configuracion.count_documents({}), 0)
        nombres = [p["proveedor"] for p in config["proveedores"]]
        self.assertEqual(nombres, ["Impotools", "Pichetto", "Icepar", "Matías Castelli"])
        impotools = config["proveedores"][0]
        self.assertEqual((impotools["ciudad"], impotools["flete_bulto"], impotools["plazo"]), ("Olavarría", 15000, "mismo_dia"))
        icepar = config["proveedores"][2]
        self.assertEqual((icepar["hora_corte"], icepar["flete_bulto"]), ("12:00", 20000))

    def test_busca_proveedor_por_nombre_y_alias(self):
        self.assertEqual(entrega_service.buscar_proveedor(self.config, "IMPOTOOLS")["proveedor"], "Impotools")
        self.assertEqual(entrega_service.buscar_proveedor(self.config, "Matias Castelli")["proveedor"], "Matías Castelli")
        self.assertEqual(entrega_service.buscar_proveedor(self.config, "CASTELLI LUBRICANTES")["proveedor"], "Matías Castelli")
        self.assertIsNone(entrega_service.buscar_proveedor(self.config, "Shell"))
        self.assertIsNone(entrega_service.buscar_proveedor(self.config, ""))

    def test_entrega_por_stock_override_y_proveedor(self):
        self.assertEqual(entrega_service.entrega_producto({"stock": 2, "proveedor": "Pichetto"}, self.config)["plazo"], "inmediato")
        # Si piden más que el stock, manda el plazo del proveedor.
        self.assertEqual(entrega_service.entrega_producto({"stock": 2, "proveedor": "Pichetto"}, self.config, 5)["plazo"], "mismo_dia")
        castelli = {"stock": 0, "proveedor": "Matias Castelli"}
        self.assertEqual(entrega_service.entrega_producto(castelli, self.config)["plazo"], "dia_siguiente")
        self.assertTrue(entrega_service.entrega_producto({**castelli, "plazo_entrega": "inmediato"}, self.config)["inmediata"])
        pichetto = entrega_service.entrega_producto({"stock": 0, "proveedor": "Pichetto"}, self.config)
        self.assertEqual(pichetto, {
            "plazo": "mismo_dia", "hora_corte": "12:00", "texto": "a la tarde (aprox. 17 h)",
            "inmediata": False, "origen": "proveedor",
        })
        self.assertNotIn("flete_bulto", pichetto)
        self.assertIsNone(entrega_service.entrega_producto({"stock": 0, "proveedor": "Otro"}, self.config))

    def test_validaciones_de_config(self):
        limpio = entrega_service.limpiar_config({"proveedores": [
            {"proveedor": "Nuevo", "plazo": "dia_siguiente", "hora_corte": "9", "flete_bulto": "1000", "alias": "N1, N2"},
        ], "feriados_extra": ["2027-01-02", ""]})
        self.assertEqual(limpio["proveedores"][0]["hora_corte"], "09:00")
        self.assertEqual(limpio["proveedores"][0]["alias"], ["N1", "N2"])
        self.assertEqual(limpio["feriados_extra"], ["2027-01-02"])
        for malo in (
            {"proveedores": [{"proveedor": "X1", "plazo": "rapidisimo"}]},
            {"proveedores": [{"proveedor": "X1", "plazo": "mismo_dia", "hora_corte": "25:00"}]},
            {"proveedores": [{"proveedor": "X1", "plazo": "mismo_dia", "flete_bulto": -1}]},
            {"proveedores": [{"proveedor": "X1", "plazo": "mismo_dia"}, {"proveedor": "x1", "plazo": "inmediato"}]},
            {"proveedores": [], "feriados_extra": ["31/12/2026"]},
        ):
            with self.assertRaises(ValueError):
                entrega_service.limpiar_config(malo)

    def test_feriados_2027(self):
        feriados = entrega_service.feriados(self.config)
        for fecha in ("2027-01-01", "2027-02-08", "2027-02-09", "2027-03-26", "2027-06-21", "2027-08-16", "2027-10-11"):
            self.assertIn(fecha, feriados)


class RutasTests(unittest.TestCase):
    def setUp(self):
        self.db = base()
        self.parches = [
            patch.object(producto_routes, "db", self.db),
            patch.object(security_service, "db", self.db),
            patch.object(logistica_routes, "db", self.db),
            patch.object(carrito_routes, "db", self.db),
            patch.object(auditoria_middleware, "_base", lambda: self.db),
        ]
        for parche in self.parches:
            parche.start()
        self.cliente = TestClient(main.app)

    def tearDown(self):
        for parche in self.parches:
            parche.stop()

    def admin(self):
        return {"Authorization": f"Bearer {create_token('admin@rapel.test')}"}

    def cliente_h(self):
        return {"Authorization": f"Bearer {create_token('cliente@rapel.test')}"}

    def producto(self, codigo):
        return self.db.productos.find_one({"codigo": codigo})

    # ---------------- tienda ----------------

    def test_listado_tienda_trae_entrega_sin_datos_internos(self):
        r = self.cliente.get("/productos/listado", params={"facetas": "false", "limite": 50})
        self.assertEqual(r.status_code, 200, r.text)
        items = {p["codigo"]: p for p in r.json()["items"]}
        self.assertNotIn("H1", items)  # no disponible en la tienda
        self.assertEqual(items["I1"]["entrega"]["plazo"], "mismo_dia")
        self.assertTrue(items["I2"]["entrega"]["inmediata"])  # stock propio
        self.assertEqual(items["C1"]["entrega"]["plazo"], "dia_siguiente")
        self.assertTrue(items["C2"]["entrega"]["inmediata"])
        self.assertNotIn("entrega", items["L1"])  # solo consulta: sin plazo
        self.assertNotIn("entrega", items["X1"])
        texto = r.text
        self.assertNotIn("flete", texto)
        self.assertNotIn("plazo_entrega", texto)
        self.assertNotIn("Olavarr", texto)

    def test_ficha_trae_entrega(self):
        r = self.cliente.get("/productos/P1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["entrega"]["hora_corte"], "12:00")
        self.assertEqual(self.cliente.get("/productos/H1").status_code, 404)
        con_stock = self.cliente.get("/productos/I2").json()
        self.assertTrue(con_stock["entrega"]["inmediata"])
        self.assertEqual(con_stock["entrega_si_falta"]["plazo"], "mismo_dia")
        self.assertNotIn("entrega_si_falta", self.cliente.get("/productos/P1").json())

    def test_logistica_publica_sin_flete(self):
        r = self.cliente.get("/logistica/publica")
        self.assertEqual(r.status_code, 200)
        self.assertIn("2027-01-01", r.json()["feriados"])
        self.assertNotIn("flete", r.text)
        self.assertNotIn("Impotools", r.text)

    def test_carrito_con_entrega_segun_cantidad(self):
        self.db.carritos.insert_one({"cliente_email": "cliente@rapel.test", "items": [
            {"codigo": "I2", "nombre": "Amoladora", "cantidad": 2, "precio": 1000},
            {"codigo": "I2", "nombre": "Amoladora", "cantidad": 5, "precio": 1000},
        ]})
        r = self.cliente.get("/carrito/cliente@rapel.test", headers=self.cliente_h())
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["items"]
        self.assertEqual(items[0]["entrega"]["plazo"], "inmediato")
        self.assertEqual(items[1]["entrega"]["plazo"], "mismo_dia")
        self.assertNotIn("flete", r.text)

    # ---------------- panel: logística ----------------

    def test_logistica_admin_y_guardar(self):
        self.assertIn(self.cliente.get("/logistica/admin", headers=self.cliente_h()).status_code, (401, 403))
        r = self.cliente.get("/logistica/admin", headers=self.admin())
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertFalse(datos["guardada"])
        provs = {p["valor"]: p["configurado"] for p in datos["proveedores_productos"]}
        self.assertEqual(provs["Matias Castelli"], "Matías Castelli")
        self.assertEqual(provs["Shell"], "")

        nuevos = datos["proveedores"]
        nuevos[0]["flete_bulto"] = 18000
        nuevos[1]["hora_corte"] = "11:30"
        r = self.cliente.put("/logistica/admin", json={"proveedores": nuevos, "feriados_extra": []}, headers=self.admin())
        self.assertEqual(r.status_code, 200, r.text)
        guardado = self.db.configuracion.find_one({"_id": "logistica_proveedores"})
        self.assertEqual(guardado["proveedores"][0]["flete_bulto"], 18000)
        self.assertEqual(self.cliente.get("/productos/P1").json()["entrega"]["hora_corte"], "11:30")
        self.assertEqual(self.db.auditoria.count_documents({"entidad": "logistica"}), 1)

        malo = [{"proveedor": "Pichetto", "plazo": "mismo_dia", "hora_corte": "99"}]
        r = self.cliente.put("/logistica/admin", json={"proveedores": malo}, headers=self.admin())
        self.assertEqual(r.status_code, 400)

    def test_override_de_plazo_por_producto(self):
        r = self.cliente.patch("/productos/C1", json={"plazo_entrega": "inmediato"}, headers=self.admin())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.producto("C1")["plazo_entrega"], "inmediato")
        r = self.cliente.patch("/productos/C1", json={"plazo_entrega": ""}, headers=self.admin())
        self.assertEqual(self.producto("C1")["plazo_entrega"], "")
        r = self.cliente.patch("/productos/C1", json={"plazo_entrega": "ya"}, headers=self.admin())
        self.assertEqual(r.status_code, 422)

    # ---------------- disponible en la tienda ----------------

    def test_interruptor_disponible_en_tienda(self):
        r = self.cliente.patch("/productos/I1/tienda", json={"disponible": False}, headers=self.admin())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(self.producto("I1")["activo"])
        self.assertEqual(self.cliente.get("/productos/I1").status_code, 404)
        # Sigue en el panel (No disponibles) con el resto de sus datos intactos.
        panel = self.cliente.get("/productos/admin/listado", params={"estado": "inactivos", "facetas": "false"}, headers=self.admin()).json()
        self.assertIn("I1", [p["codigo"] for p in panel["items"]])
        self.assertTrue(self.producto("I1")["venta_habilitada"])

        r = self.cliente.patch("/productos/I1/tienda", json={"disponible": True}, headers=self.admin())
        self.assertTrue(r.json()["cambio"])
        self.assertTrue(self.producto("I1")["activo"])
        r = self.cliente.patch("/productos/I1/tienda", json={"disponible": True}, headers=self.admin())
        self.assertFalse(r.json()["cambio"])
        self.assertEqual(self.db.auditoria.count_documents({"entidad": "producto", "accion": {"$in": ["agregar_a_tienda", "sacar_de_tienda"]}}), 2)
        self.assertEqual(self.cliente.patch("/productos/NO/tienda", json={"disponible": True}, headers=self.admin()).status_code, 404)
        self.assertIn(self.cliente.patch("/productos/I1/tienda", json={"disponible": False}, headers=self.cliente_h()).status_code, (401, 403))

    def test_masivo_sacar_y_agregar_por_proveedor_con_conteo(self):
        r = self.cliente.post("/productos/estado-masivo", json={"proveedor": "impotools", "accion": "ocultar"}, headers=self.admin())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["afectados"], 2)  # I1 e I2 (H1 ya estaba oculto)
        self.assertTrue(self.producto("I1")["activo"])  # vista previa: no cambia nada
        r = self.cliente.post("/productos/estado-masivo", json={
            "proveedor": "impotools", "accion": "ocultar", "dry_run": False, "motivo": "Sacar de la tienda (panel)",
        }, headers=self.admin())
        self.assertEqual(r.json()["modificados"], 2)
        self.assertFalse(self.producto("I2")["activo"])
        r = self.cliente.post("/productos/estado-masivo", json={"codigos": ["I1", "H1"], "accion": "mostrar"}, headers=self.admin())
        self.assertEqual(r.json()["afectados"], 2)

    def test_masivo_con_filtro_venta(self):
        r = self.cliente.post("/productos/estado-masivo", json={"venta": "consulta", "accion": "ocultar"}, headers=self.admin())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([p["codigo"] for p in r.json()["vista_previa"]], ["L1"])
        r = self.cliente.post("/productos/estado-masivo", json={"accion": "ocultar"}, headers=self.admin())
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
