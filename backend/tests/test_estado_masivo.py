"""Rubros de Repuestos en el panel y cambios masivos de venta/visibilidad:
GET /productos/admin/opciones (rubros con cantidad) y POST /productos/estado-masivo.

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
import routes.productos as producto_routes  # noqa: E402
import services.security_service as security_service  # noqa: E402
from services.jwt_service import create_token  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402


def _p(codigo, categoria, tipo="", marca="", proveedor="", **extra):
    base = {
        "codigo": codigo, "sku": codigo, "nombre": extra.pop("nombre", f"Artículo {codigo}"),
        "categoria": categoria, "tipo": tipo, "marca": marca, "proveedor": proveedor,
        "precio": 1000, "precio_base": 1000, "coeficiente": 1.0, "stock": 0,
        "activo": True, "venta_habilitada": False, "solo_consulta": True,
    }
    base.update(extra)
    return base


def base():
    database = BaseMemoria()
    for doc in (
        _p("F1", "Repuestos", "FRENOS", "FREMEC", "Icepar", nombre="Pastilla de freno Gol"),
        _p("F2", "Repuestos", "FRENOS", "FREMEC", "Icepar", nombre="Disco de freno Gol"),
        _p("F3", "Repuestos", "Frenos", "FRENO SILENT", "Pichetto", nombre="Pastilla Corsa"),
        _p("F4", "Repuestos", "FRENOS", "FREMEC", "Icepar", venta_habilitada=True, solo_consulta=False),
        _p("D1", "Repuestos", "DISTRIBUCION", "GATES", "Icepar", nombre="Kit distribución"),
        _p("D2", "Repuestos", "DISTRIBUCION", "GATES", "Icepar", activo=False),
        _p("L1", "Lubricantes", "", "Shell", "Shell", nombre="Aceite Helix 5W-30"),
        _p("N1", "Neumáticos", "", "Dunlop", "DUNLOP-FALKEN", nombre="Neumático 175/70 R13"),
        _p("H1", "Herramientas", "Auto", "EMTOP", "Impotools", venta_habilitada=True, solo_consulta=False),
        _p("X1", "string", "", "", "", activo=False),
    ):
        database.productos.insert_one(doc)
    database.clientes.insert_one({"email": "admin@rapel.test", "rol": "ADMIN", "activo": True})
    database.clientes.insert_one({"email": "cliente@rapel.test", "rol": "CLIENTE", "activo": True, "tipo": "B2C"})
    return database


class EstadoMasivoTests(unittest.TestCase):
    def setUp(self):
        self.db = base()
        self.parches = [
            patch.object(producto_routes, "db", self.db),
            patch.object(security_service, "db", self.db),
        ]
        for parche in self.parches:
            parche.start()
        self.cliente = TestClient(main.app)

    def tearDown(self):
        for parche in self.parches:
            parche.stop()

    def admin(self):
        return {"Authorization": f"Bearer {create_token('admin@rapel.test')}"}

    def producto(self, codigo):
        return self.db.productos.find_one({"codigo": codigo})

    def post(self, **cuerpo):
        return self.cliente.post("/productos/estado-masivo", json=cuerpo, headers=self.admin())

    # ---------------- opciones / rubros ----------------

    def test_opciones_con_rubros_de_la_categoria_y_conteos(self):
        r = self.cliente.get("/productos/admin/opciones", params={"categoria": "Repuestos"}, headers=self.admin())
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        # Compatibilidad: las listas de siempre siguen siendo textos.
        self.assertIn("Repuestos", datos["categorias"])
        self.assertIn("FRENOS", datos["tipos"])
        conteo = {g["valor"]: g["cantidad"] for g in datos["conteos"]["categorias"]}
        self.assertEqual(conteo["Repuestos"], 5)  # sólo activos
        rubros = {g["valor"]: g["cantidad"] for g in datos["rubros"]}
        # FRENOS y "Frenos" se agrupan; sólo los rubros de Repuestos.
        self.assertEqual(rubros, {"FRENOS": 4, "DISTRIBUCION": 1})

    def test_opciones_solo_rubros_y_estado(self):
        r = self.cliente.get(
            "/productos/admin/opciones",
            params={"categoria": "Repuestos", "solo": "rubros", "estado": "todos"}, headers=self.admin(),
        ).json()
        self.assertEqual(set(r), {"categoria", "rubros"})
        self.assertEqual({g["valor"]: g["cantidad"] for g in r["rubros"]}, {"FRENOS": 4, "DISTRIBUCION": 2})
        sin_categoria = self.cliente.get("/productos/admin/opciones", headers=self.admin()).json()
        self.assertEqual(sin_categoria["rubros"], [])

    def test_requiere_admin(self):
        cliente = {"Authorization": f"Bearer {create_token('cliente@rapel.test')}"}
        r = self.cliente.post("/productos/estado-masivo", json={"categoria": "Repuestos", "accion": "ocultar"}, headers=cliente)
        self.assertEqual(r.status_code, 403)
        r = self.cliente.post("/productos/estado-masivo", json={"categoria": "Repuestos", "accion": "ocultar"})
        self.assertIn(r.status_code, (401, 403))

    # ---------------- estado masivo ----------------

    def test_vista_previa_no_guarda_nada(self):
        r = self.post(categoria="Repuestos", rubro="frenos", accion="habilitar_venta")
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertTrue(datos["dry_run"])
        self.assertEqual((datos["coinciden"], datos["afectados"], datos["ya_estaban"]), (4, 3, 1))
        self.assertEqual([p["codigo"] for p in datos["vista_previa"]], ["F1", "F2", "F3"])
        self.assertFalse(self.producto("F1")["venta_habilitada"])
        self.assertEqual(self.db.auditoria.count_documents({}), 0)

    def test_aplicar_habilitar_venta_con_motivo_y_auditoria(self):
        r = self.post(categoria="Repuestos", rubro="FRENOS", marca="fremec", accion="habilitar_venta", dry_run=False)
        self.assertEqual(r.status_code, 400)  # sin motivo
        self.assertIn("motivo", r.json()["detail"])
        r = self.post(categoria="Repuestos", rubro="FRENOS", marca="fremec", accion="habilitar_venta",
                      dry_run=False, motivo="Lista Icepar revisada")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["modificados"], 2)
        for codigo in ("F1", "F2"):
            p = self.producto(codigo)
            self.assertIs(p["venta_habilitada"], True)
            self.assertIs(p["solo_consulta"], False)
        self.assertIs(self.producto("F3")["venta_habilitada"], False)  # otra marca
        linea = self.db.auditoria.find_one({"accion": "masivo_habilitar_venta"})
        self.assertEqual(linea["entidad"], "producto")
        self.assertEqual(linea["motivo"], "Lista Icepar revisada")
        self.assertTrue(linea["sensible"])
        self.assertEqual(linea["extra"]["modificados"], 2)
        self.assertEqual(linea["extra"]["filtros"]["rubro"], "FRENOS")
        self.assertEqual(linea["usuario"], "admin@rapel.test")

    def test_aceites_y_neumaticos_nunca_se_habilitan(self):
        r = self.post(texto="aceite", accion="habilitar_venta").json()
        self.assertEqual((r["afectados"], r["omitidos_solo_consulta"]), (0, 1))
        self.assertIn("aceites/neumáticos", r["aviso_solo_consulta"])
        r = self.post(proveedor="dunlop-falken", accion="habilitar_venta", dry_run=False, motivo="probar regla").json()
        self.assertEqual((r["modificados"], r["omitidos_solo_consulta"]), (0, 1))
        self.assertIs(self.producto("N1")["venta_habilitada"], False)
        self.assertIs(self.producto("L1")["solo_consulta"], True)
        # Ocultarlos sí se puede.
        r = self.post(categoria="Neumáticos", accion="ocultar", dry_run=False, motivo="sin stock").json()
        self.assertEqual(r["modificados"], 1)
        self.assertIs(self.producto("N1")["activo"], False)

    def test_pasar_a_solo_consulta_mantiene_coherencia(self):
        r = self.post(categoria="Herramientas", accion="solo_consulta", dry_run=False, motivo="revisar precios").json()
        self.assertEqual(r["modificados"], 1)
        p = self.producto("H1")
        self.assertEqual((p["venta_habilitada"], p["solo_consulta"]), (False, True))

    def test_mostrar_y_ocultar(self):
        r = self.post(categoria="Repuestos", rubro="DISTRIBUCION", accion="mostrar").json()
        self.assertEqual((r["coinciden"], r["afectados"]), (1, 1))  # sólo los inactivos
        self.post(categoria="Repuestos", rubro="DISTRIBUCION", accion="mostrar", dry_run=False, motivo="volver a publicar")
        self.assertIs(self.producto("D2")["activo"], True)
        r = self.post(categoria="Repuestos", accion="ocultar", dry_run=False, motivo="ocultar repuestos").json()
        self.assertEqual(r["modificados"], 6)
        self.assertEqual(self.db.productos.count_documents({"categoria": "Repuestos", "activo": True}), 0)
        # Nunca toca los artículos basura de categoría "string".
        r = self.post(texto="X1", accion="mostrar").json()
        self.assertEqual(r["afectados"], 0)

    def test_estado_todos_incluye_inactivos(self):
        r = self.post(categoria="Repuestos", rubro="DISTRIBUCION", accion="habilitar_venta").json()
        self.assertEqual(r["afectados"], 1)
        r = self.post(categoria="Repuestos", rubro="DISTRIBUCION", accion="habilitar_venta", estado="todos").json()
        self.assertEqual(r["afectados"], 2)

    def test_validaciones(self):
        self.assertEqual(self.post(accion="ocultar").status_code, 400)  # sin filtro
        self.assertEqual(self.post(categoria="Repuestos", accion="borrar").status_code, 422)
        self.assertEqual(self.post(categoria="Repuestos", accion="ocultar", estado="x").status_code, 422)

    def test_precios_masivo_por_rubro_sin_distinguir_mayusculas(self):
        r = self.cliente.post("/productos/precios-masivo",
                              json={"categoria": "Repuestos", "tipo": "FRENOS", "porcentaje": 10},
                              headers=self.admin())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["afectados"], 4)  # FRENOS + "Frenos", sólo activos

    def test_ruta_registrada(self):
        self.assertIn("/productos/estado-masivo", main.app.openapi()["paths"])

    def test_middleware_no_la_toma_como_codigo_de_producto(self):
        from services.auditoria_middleware import ruta_auditada
        self.assertIsNone(ruta_auditada("POST", "/productos/estado-masivo"))
        self.assertEqual(ruta_auditada("PATCH", "/productos/F1")[0], "producto")


if __name__ == "__main__":
    unittest.main()
