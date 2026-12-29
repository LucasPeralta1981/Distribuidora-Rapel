"""Reglas de precio mayorista por marca y rubro (clientes B2B).

Usan la base en memoria (tests/memoria_db.py): no se conectan a Mongo.
"""

import os
import random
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
import routes.productos as producto_routes  # noqa: E402
import routes.reglas_mayorista as reglas_routes  # noqa: E402
import services.security_service as security_service  # noqa: E402
from services import catalogo_service, mayorista_service, precio_service  # noqa: E402
from services.jwt_service import create_token  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402

B2B = {"email": "taller@rapel.test", "rol": "CLIENTE", "tipo": "B2B"}
B2C = {"email": "cliente@rapel.test", "rol": "CLIENTE", "tipo": "B2C"}


def _p(codigo, precio, nombre, marca="EMTOP", proveedor="Impotools", **extra):
    doc = {
        "codigo": codigo, "sku": codigo, "nombre": nombre, "marca": marca, "proveedor": proveedor,
        "categoria": "Herramientas", "tipo": "", "precio": precio, "precio_mayorista": None,
        "stock": 0, "activo": True, "venta_habilitada": True, "a_pedido": True,
    }
    doc.update(extra)
    return doc


def base():
    database = BaseMemoria()
    for doc in (
        _p("EMYH1350", 11538, "Aceitera 500 mL 100% Metálica"),
        _p("EMBAT20", 100000, "Taladro Atornillador a Batería 20V"),
        _p("EMINAL", 50000, "Amoladora inalámbrica 20V"),
        _p("EMCARO", 10000, "Llave caro"),            # costo alto: queda topeada
        _p("EMMAN", 20000, "Pinza con precio manual", precio_mayorista=17000),
        _p("EMCONS", 30000, "Generador sólo consulta", venta_habilitada=False),
        _p("ESINMARCA", 8000, "Martillo sin marca cargada", marca=""),  # EMTOP inferida
        _p("SH1", 9000, "Aceite Helix", marca="Shell", proveedor="Shell", categoria="Lubricantes"),
    ):
        database.productos.insert_one(doc)
    database.ofertas_proveedor.insert_one({"producto_codigo": "EMCARO", "costo": 9000.4, "activo": True})
    database.ofertas_proveedor.insert_one({"producto_codigo": "EMCARO", "costo": 9500, "activo": True})
    database.ofertas_proveedor.insert_one({"producto_codigo": "EMYH1350", "costo": 7894.63, "activo": True})
    database.ofertas_proveedor.insert_one({"producto_codigo": "EMYH1350", "costo": 1, "activo": False})
    database.clientes.insert_one({"email": "admin@rapel.test", "rol": "ADMIN", "activo": True})
    return database


class ReglasMayoristaTests(unittest.TestCase):
    def setUp(self):
        self.db = base()
        self.parches = [
            patch.object(producto_routes, "db", self.db),
            patch.object(reglas_routes, "db", self.db),
            patch.object(mayorista_service, "db", self.db),
            patch.object(security_service, "db", self.db),
        ]
        for parche in self.parches:
            parche.start()
        mayorista_service.invalidar_cache()
        self.cliente = TestClient(main.app)

    def tearDown(self):
        for parche in self.parches:
            parche.stop()
        mayorista_service.invalidar_cache()

    def admin(self):
        return {"Authorization": f"Bearer {create_token('admin@rapel.test')}"}

    def regla(self, **datos):
        r = self.cliente.post("/reglas-mayorista/", json=datos, headers=self.admin())
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def precio(self, codigo, usuario=B2B):
        return precio_service.precio_para_usuario(self.db.productos.find_one({"codigo": codigo}), usuario)

    # ---------------- cálculo ----------------

    def test_sin_reglas_el_precio_queda_como_antes(self):
        self.assertEqual(self.precio("EMYH1350"), 11538)
        self.assertEqual(self.precio("EMMAN"), 17000)  # manual sigue andando

    def test_regla_de_marca_25_por_ciento_redondea_a_peso(self):
        self.regla(marca="EMTOP", porcentaje=25)
        self.assertEqual(self.precio("EMYH1350"), 8654)
        self.assertEqual(self.precio("EMYH1350", B2C), 11538)  # el consumidor final no cambia
        self.assertEqual(self.precio("SH1"), 9000)            # otra marca no cambia
        self.assertEqual(self.precio("ESINMARCA"), 6000)      # EMTOP inferida (Impotools, código E…)

    def test_rubro_dentro_de_la_marca_gana_a_la_regla_general(self):
        self.regla(marca="EMTOP", porcentaje=25)
        self.regla(marca="emtop", contiene="batería, inalambrica", porcentaje=15, nombre="Batería")
        self.assertEqual(self.precio("EMBAT20"), 85000)
        self.assertEqual(self.precio("EMINAL"), 42500)  # sin acentos ni mayúsculas
        self.assertEqual(self.precio("EMYH1350"), 8654)

    def test_precio_manual_gana_sobre_la_regla(self):
        self.regla(marca="EMTOP", porcentaje=25)
        self.assertEqual(self.precio("EMMAN"), 17000)

    def test_nunca_debajo_del_costo(self):
        self.regla(marca="EMTOP", porcentaje=25)
        # 10000 × 0,75 = 7500 < costo 9000,40 (oferta activa más barata) → 9001
        self.assertEqual(self.precio("EMCARO"), 9001)
        calculo = mayorista_service.calcular(self.db.productos.find_one({"codigo": "EMCARO"}))
        self.assertTrue(calculo["topeado_por_costo"])
        # El manual también respeta el costo.
        self.db.productos.update_one({"codigo": "EMCARO"}, {"$set": {"precio_mayorista": 5000}})
        self.assertEqual(self.precio("EMCARO"), 9001)

    def test_regla_pausada_no_aplica(self):
        regla_id = self.regla(marca="EMTOP", porcentaje=25)
        r = self.cliente.put(f"/reglas-mayorista/{regla_id}", json={"activo": False}, headers=self.admin())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.precio("EMYH1350"), 11538)

    def test_sobrevive_a_un_cambio_de_lista(self):
        self.regla(marca="EMTOP", porcentaje=25)
        self.db.productos.update_one({"codigo": "EMYH1350"}, {"$set": {"precio": 12000}})
        self.assertEqual(self.precio("EMYH1350"), 9000)

    def test_listado_de_tienda_b2b_usa_la_regla_y_no_filtra_datos_internos(self):
        self.regla(marca="EMTOP", porcentaje=25)
        self.db.productos.update_one({"codigo": "EMYH1350"}, {"$set": {"precio_costo": 1234}})
        b2b = catalogo_service.listar(self.db.productos, {"marca": "EMTOP", "limite": 50, "facetas": False}, B2B)
        por_codigo = {p["codigo"]: p for p in b2b["items"]}
        self.assertEqual(por_codigo["EMYH1350"]["precio"], 8654)
        self.assertEqual(por_codigo["EMYH1350"]["precio_tipo"], "MAYORISTA")
        self.assertEqual(por_codigo["EMCARO"]["precio"], 9001)
        for producto in b2b["items"]:
            for campo in ("precio_costo", "precio_mayorista", "maestro_codigo"):
                self.assertNotIn(campo, producto)
        b2c = catalogo_service.listar(self.db.productos, {"marca": "EMTOP", "limite": 50, "facetas": False}, B2C)
        self.assertEqual({p["codigo"]: p.get("precio") for p in b2c["items"]}["EMYH1350"], 11538)

    def test_misma_cuenta_que_la_carga_manual_del_25(self):
        # La Parte 1 cargó round(precio × 0,75) a peso entero (mitad hacia arriba).
        azar = random.Random(7)
        for precio in [azar.randint(100, 900000) for _ in range(500)] + [11538, 4583, 101, 3]:
            esperado = int(precio * 75 // 100 + (1 if (precio * 75) % 100 >= 50 else 0))
            self.assertEqual(int(mayorista_service.precio_por_regla(precio, 25)), esperado, precio)

    # ---------------- administración ----------------

    def test_crud_y_duplicados(self):
        regla_id = self.regla(marca="EMTOP", porcentaje=25)
        r = self.cliente.post("/reglas-mayorista/", json={"marca": "emtop", "porcentaje": 20}, headers=self.admin())
        self.assertEqual(r.status_code, 409)
        lista = self.cliente.get("/reglas-mayorista/", headers=self.admin()).json()
        self.assertEqual(len(lista), 1)
        self.assertEqual(lista[0]["especificidad"], 0)
        r = self.cliente.put(f"/reglas-mayorista/{regla_id}", json={"porcentaje": 20}, headers=self.admin())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.precio("EMYH1350"), 9230)  # caché invalidada al editar
        r = self.cliente.delete(f"/reglas-mayorista/{regla_id}", headers=self.admin())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.precio("EMYH1350"), 11538)

    def test_solo_admin(self):
        self.db.clientes.insert_one({"email": "taller@rapel.test", "rol": "CLIENTE", "tipo": "B2B", "activo": True})
        r = self.cliente.get("/reglas-mayorista/", headers={"Authorization": f"Bearer {create_token('taller@rapel.test')}"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.cliente.get("/reglas-mayorista/").status_code, 401)

    def test_vista_previa_cuenta_productos(self):
        r = self.cliente.post("/reglas-mayorista/vista-previa", json={"marca": "EMTOP", "porcentaje": 25}, headers=self.admin())
        self.assertEqual(r.status_code, 200, r.text)
        datos = r.json()
        # 6 EMTOP vendibles (sin el de sólo consulta, con la inferida)
        self.assertEqual(datos["coinciden"], 6)
        self.assertEqual(datos["con_precio_manual"], 1)
        self.assertEqual(datos["aplica"], 5)
        self.assertEqual(datos["topeados_por_costo"], 1)
        ejemplo = {e["codigo"]: e for e in datos["ejemplos"]}
        self.assertEqual(ejemplo["EMYH1350"]["precio_mayorista"], 8654)

        self.regla(marca="EMTOP", contiene="batería", porcentaje=15)
        datos = self.cliente.post(
            "/reglas-mayorista/vista-previa", json={"marca": "EMTOP", "porcentaje": 25}, headers=self.admin()
        ).json()
        self.assertEqual(datos["gana_otra_regla"], 1)
        self.assertEqual(datos["aplica"], 4)

    def test_quitar_precios_manuales_para_que_rija_la_regla(self):
        regla_id = self.regla(marca="EMTOP", porcentaje=25)
        url = f"/reglas-mayorista/{regla_id}/quitar-precios-manuales"
        r = self.cliente.post(url, json={}, headers=self.admin()).json()
        self.assertEqual(r, {"productos": 1, "aplicado": False})
        self.assertEqual(self.precio("EMMAN"), 17000)
        r = self.cliente.post(url, json={"aplicar": True}, headers=self.admin()).json()
        self.assertTrue(r["aplicado"])
        self.assertEqual(self.precio("EMMAN"), 15000)
        self.assertEqual(self.precio("SH1"), 9000)


if __name__ == "__main__":
    unittest.main()
