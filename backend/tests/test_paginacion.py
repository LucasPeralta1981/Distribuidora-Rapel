"""Catálogo paginado: GET /productos/listado, /productos/admin/listado,
/productos/admin/opciones, GZip y migración de índices.

Usan la base en memoria (tests/memoria_db.py): no se conectan a Mongo.
"""

import gzip
import json
import os
import sys
import time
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

from bson import ObjectId  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import routes.productos as producto_routes  # noqa: E402
import services.security_service as security_service  # noqa: E402
from scripts import migracion_paginacion  # noqa: E402
from services import catalogo_service  # noqa: E402
from services.jwt_service import create_token  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402


def _producto(codigo, nombre, categoria, marca="", precio=1000, **extra):
    base = {
        "codigo": codigo, "sku": codigo, "nombre": nombre, "marca": marca,
        "proveedor": extra.pop("proveedor", ""), "categoria": categoria, "tipo": extra.pop("tipo", ""),
        "descripcion": extra.pop("descripcion", f"Descripción de {nombre}"),
        "precio": precio, "precio_base": precio, "coeficiente": 1.0, "precio_mayorista": None,
        "stock": 5, "imagen": "", "destacado": False, "activo": True, "a_pedido": False,
        "venta_habilitada": True,
    }
    base.update(extra)
    return base


def base_catalogo():
    database = BaseMemoria()
    for doc in (
        _producto("EMYH1350", "Amoladora angular 115 mm", "Herramientas", "", 50000, proveedor="Impotools"),
        _producto("EBPK2001", "Batería de litio 20V", "Herramientas", "EMTOP", 30000, proveedor="Impotools", destacado=True),
        _producto("T100", "Taladro percutor", "Herramientas", "TOTAL", 40000, proveedor="Otro"),
        _producto("L60703", "HELIX HX3 20W-50 x 1 LT", "Lubricantes", "Shell", 10300,
                  proveedor="Shell", venta_habilitada=False, stock=0),
        _producto("L99", "Aceite Ultra 5W-30", "Lubricantes", "SHELL", 99999,
                  proveedor="Shell", venta_habilitada=False),
        _producto("N1", "Neumático 175/70 R13", "Neumáticos", "Dunlop", 80000,
                  proveedor="DUNLOP-FALKEN", venta_habilitada=False),
        _producto("G1", "Grasa de litio 500 g", "Grasas", "YPF", 5000, proveedor="YPF", precio_oferta=4500),
        _producto("ICP-1", "Correa distribución Ford Focus", "Repuestos", "GATES", 48551,
                  proveedor="Icepar", tipo="DISTRIBUCION", activo=False, a_pedido=True, stock=0),
        _producto("ICP-2", "Bomba de agua Fiat", "Repuestos", "SKF", 30000,
                  proveedor="Icepar", tipo="BOMBAS", activo=False, a_pedido=True, stock=0, sku=""),
        _producto("X1", "Producto sin categoría", "string", "", 1),
    ):
        database.productos.insert_one(doc)
    return database


def codigos(respuesta):
    return [p["codigo"] for p in respuesta["items"]]


class ServicioCatalogoTests(unittest.TestCase):
    def setUp(self):
        self.db = base_catalogo()

    def listar(self, usuario=None, admin=False, **parametros):
        return catalogo_service.listar(self.db.productos, parametros, usuario, admin=admin)

    def test_patron_sin_acentos_ni_mayusculas(self):
        import re
        patron = catalogo_service.patron_flexible("bateria")
        self.assertTrue(re.search(patron, "Batería de litio", re.I))
        self.assertTrue(re.search(catalogo_service.patron_flexible("NEUMATICO"), "neumático", re.I))
        # Los caracteres especiales se escapan.
        self.assertTrue(re.search(catalogo_service.patron_flexible("175/70 (r13)"), "175/70 (R13)", re.I))
        self.assertFalse(re.search(catalogo_service.patron_flexible("a.b"), "axb", re.I))

    def test_tienda_solo_activos_y_con_categoria(self):
        r = self.listar()
        self.assertEqual(r["total"], 7)
        self.assertNotIn("ICP-1", codigos(r))
        self.assertNotIn("X1", codigos(r))

    def test_busqueda_por_palabras_en_cualquier_campo(self):
        self.assertEqual(codigos(self.listar(buscar="bateria")), ["EBPK2001"])
        self.assertEqual(codigos(self.listar(buscar="litio grasa")), ["G1"])
        self.assertEqual(codigos(self.listar(buscar="emyh13")), ["EMYH1350"])
        self.assertEqual(codigos(self.listar(buscar="NEUMATICO")), ["N1"])
        # Busca también en la descripción.
        self.assertEqual(codigos(self.listar(buscar="descripción de taladro")), ["T100"])
        self.assertEqual(self.listar(buscar="no-existe-xyz")["total"], 0)

    def test_marca_emtop_inferida_de_impotools(self):
        r = self.listar(marca="emtop", orden="codigo")
        self.assertEqual(codigos(r), ["EBPK2001", "EMYH1350"])
        self.assertEqual(self.listar(buscar="emtop")["total"], 2)
        marcas = {m["valor"]: m["cantidad"] for m in self.listar()["facetas"]["marcas"]}
        self.assertEqual(marcas["EMTOP"], 2)
        # "Shell" y "SHELL" son la misma marca.
        self.assertEqual(sum(1 for m in marcas if m.lower() == "shell"), 1)
        self.assertEqual(self.listar(marca="Shell")["total"], 2)

    def test_facetas_respetan_el_resto_de_los_filtros(self):
        r = self.listar(categoria="Herramientas")
        self.assertEqual(r["total"], 3)
        categorias = {c["valor"]: c["cantidad"] for c in r["facetas"]["categorias"]}
        # Las categorías ignoran la categoría elegida (para poder cambiar).
        self.assertEqual(categorias, {"Herramientas": 3, "Lubricantes": 2, "Neumáticos": 1, "Grasas": 1})
        marcas = {m["valor"] for m in r["facetas"]["marcas"]}
        self.assertEqual(marcas, {"EMTOP", "TOTAL"})
        r = self.listar(buscar="litio")
        self.assertEqual({c["valor"] for c in r["facetas"]["categorias"]}, {"Herramientas", "Grasas"})

    def test_paginacion_total_y_hay_mas(self):
        r = self.listar(limite=3, pagina=1, orden="codigo")
        self.assertEqual((r["total"], r["paginas"], r["hay_mas"]), (7, 3, True))
        vistos = codigos(r)
        vistos += codigos(self.listar(limite=3, pagina=2, orden="codigo", facetas=False))
        ultima = self.listar(limite=3, pagina=3, orden="codigo", facetas=False)
        vistos += codigos(ultima)
        self.assertFalse(ultima["hay_mas"])
        self.assertNotIn("facetas", ultima)
        self.assertEqual(len(vistos), 7)
        self.assertEqual(len(set(vistos)), 7)
        self.assertEqual(self.listar(limite=500)["limite"], catalogo_service.LIMITE_MAXIMO)

    def test_solo_consulta_sin_precio_y_al_final_del_orden_por_precio(self):
        r = self.listar(orden="precio-desc")
        lista = r["items"]
        consulta = [p for p in lista if p.get("solo_consulta")]
        self.assertEqual({p["codigo"] for p in consulta}, {"L60703", "L99", "N1"})
        for p in consulta:
            self.assertNotIn("precio", p)
            self.assertNotIn("precio_base", p)
        # Los de solo consulta van al final (su precio no se deduce del orden).
        self.assertEqual([p["codigo"] for p in lista[:4]], ["EMYH1350", "T100", "EBPK2001", "G1"])
        self.assertTrue(all(p.get("solo_consulta") for p in lista[4:]))
        # Página que cruza el corte entre con precio y solo consulta.
        cruce = self.listar(orden="precio-asc", limite=3, pagina=2, facetas=False)
        self.assertEqual(codigos(cruce)[0], "EMYH1350")
        self.assertTrue(all(p.get("solo_consulta") for p in cruce["items"][1:]))
        # El filtro por precio no devuelve artículos de solo consulta.
        r = self.listar(precio_min=9000, precio_max=100000)
        self.assertNotIn("L99", codigos(r))
        self.assertEqual(set(codigos(r)), {"EMYH1350", "T100", "EBPK2001"})

    def test_filtros_destacado_oferta_disponible(self):
        self.assertEqual(codigos(self.listar(destacado=True)), ["EBPK2001"])
        self.assertEqual(codigos(self.listar(oferta=True)), ["G1"])
        disponibles = set(codigos(self.listar(disponible=True)))
        self.assertEqual(disponibles, {"EMYH1350", "EBPK2001", "T100", "G1"})

    def test_listado_tienda_no_trae_descripcion(self):
        item = self.listar(buscar="taladro")["items"][0]
        self.assertNotIn("descripcion", item)
        self.assertNotIn("coeficiente", item)

    def test_admin_ve_inactivos_base_y_filtros_propios(self):
        admin = {"rol": "ADMIN"}
        todos = self.listar(usuario=admin, admin=True, estado="todos")
        self.assertEqual(todos["total"], 10)
        inactivos = self.listar(usuario=admin, admin=True, estado="inactivos", orden="codigo")
        self.assertEqual(codigos(inactivos), ["ICP-1", "ICP-2"])
        self.assertIn("precio_base", inactivos["items"][0])
        self.assertIn("descripcion", inactivos["items"][0])
        icepar = self.listar(usuario=admin, admin=True, estado="todos", proveedor="icepar", categoria="Repuestos")
        self.assertEqual(icepar["total"], 2)
        tipos = {t["valor"] for t in icepar["facetas"]["subcategorias"]}
        self.assertEqual(tipos, {"DISTRIBUCION", "BOMBAS"})
        self.assertEqual(self.listar(usuario=admin, admin=True, estado="todos", subcategoria="bombas")["total"], 1)
        consulta = self.listar(usuario=admin, admin=True, venta="consulta")
        self.assertEqual(consulta["total"], 3)
        self.assertEqual(consulta["items"][0]["precio"] > 0, True)  # el admin ve el precio
        self.assertEqual(codigos(self.listar(usuario=admin, admin=True, estado="todos", sin_sku=True)), ["ICP-2"])


class RutasCatalogoTests(unittest.TestCase):
    def setUp(self):
        self.db = base_catalogo()
        self.db.clientes.insert_one({"email": "admin@rapel.test", "rol": "ADMIN", "activo": True})
        self.db.clientes.insert_one({"email": "cliente@rapel.test", "rol": "CLIENTE", "activo": True, "tipo": "B2C"})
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

    def test_listado_no_choca_con_la_ficha(self):
        r = self.cliente.get("/productos/listado", params={"categoria": "Herramientas", "limite": 2})
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual((datos["total"], len(datos["items"]), datos["hay_mas"]), (3, 2, True))
        self.assertIn("facetas", datos)
        # La ficha sigue funcionando.
        self.assertEqual(self.cliente.get("/productos/T100").json()["codigo"], "T100")
        self.assertEqual(self.cliente.get("/productos/ICP-1").status_code, 404)

    def test_limite_maximo_y_validaciones(self):
        self.assertEqual(self.cliente.get("/productos/listado", params={"limite": 101}).status_code, 422)
        self.assertEqual(self.cliente.get("/productos/listado", params={"pagina": 0}).status_code, 422)
        self.assertEqual(self.cliente.get("/productos/listado", params={"precio_min": -1}).status_code, 422)
        # Orden desconocido: se usa el por defecto.
        self.assertEqual(self.cliente.get("/productos/listado", params={"orden": "x"}).json()["orden"], "relevancia")

    def test_endpoint_viejo_sigue_igual(self):
        r = self.cliente.get("/productos/")
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.json(), list)
        self.assertEqual(len(r.json()), 8)  # activos (incluye el de categoría "string", como antes)

    def test_destacados_con_limite(self):
        self.assertEqual([p["codigo"] for p in self.cliente.get("/productos/destacados").json()], ["EBPK2001"])
        self.assertEqual(len(self.cliente.get("/productos/destacados", params={"limite": 1}).json()), 1)

    def test_admin_requiere_sesion_de_admin(self):
        self.assertIn(self.cliente.get("/productos/admin/listado").status_code, (401, 403))
        cliente = {"Authorization": f"Bearer {create_token('cliente@rapel.test')}"}
        self.assertEqual(self.cliente.get("/productos/admin/listado", headers=cliente).status_code, 403)
        self.assertIn(self.cliente.get("/productos/admin/opciones").status_code, (401, 403))

    def test_admin_listado_y_opciones(self):
        r = self.cliente.get("/productos/admin/listado", params={"estado": "todos", "buscar": "bomba"}, headers=self.admin())
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual([p["codigo"] for p in datos["items"]], ["ICP-2"])
        self.assertEqual(datos["total_catalogo"], 10)
        self.assertEqual(datos["sin_sku"], 1)
        self.assertIn("proveedores", datos["facetas"])
        self.assertEqual(
            self.cliente.get("/productos/admin/listado", params={"estado": "otro"}, headers=self.admin()).status_code, 422
        )
        opciones = self.cliente.get("/productos/admin/opciones", headers=self.admin()).json()
        self.assertIn("Herramientas", opciones["categorias"])
        self.assertNotIn("Repuestos", opciones["categorias"])  # sólo activos
        self.assertIn("Impotools", opciones["proveedores"])

    def test_gzip(self):
        for i in range(60):
            self.db.productos.insert_one(_producto(f"Z{i:03d}", f"Llave combinada {i} mm", "Herramientas", "EMTOP", 1000 + i))
        r = self.cliente.get("/productos/listado", params={"limite": 60}, headers={"Accept-Encoding": "gzip"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("content-encoding"), "gzip")
        sin = self.cliente.get("/productos/listado", params={"limite": 60}, headers={"Accept-Encoding": "identity"})
        self.assertIsNone(sin.headers.get("content-encoding"))
        self.assertEqual(r.json(), sin.json())


class TamanioConVeinticincoMilTests(unittest.TestCase):
    """Mide la primera página de /productos con 25.000 artículos falsos."""

    def test_primera_pagina_con_25000_productos(self):
        database = BaseMemoria()
        marcas = ["GATES", "SKF", "DAYCO", "BOSCH", "NGK", "EMTOP", "TOTAL", "Shell"]
        tipos = ["DISTRIBUCION", "BOMBAS", "FILTROS", "FRENOS", "SUSPENSION"]
        docs = []
        for i in range(25000):
            docs.append(_producto(
                f"ICP-{i:05d}",
                f"CO DIST {i:05d}X22XS/5669XS FORD Focus/Fiesta Duratec 1.6 sigma",
                "Repuestos" if i % 4 else "Herramientas",
                marcas[i % len(marcas)],
                10000 + i,
                proveedor="Icepar",
                tipo=tipos[i % len(tipos)],
                descripcion=(
                    f"CO DIST {i:05d} FORD Focus/Fiesta Duratec 1.6 sigma. Marca {marcas[i % len(marcas)]}, "
                    f"código {i:05d}X22XS. Rubro: Distribucion. Producto a pedido: consultá disponibilidad."
                ),
                a_pedido=True, stock=0,
                imagen=f"https://res.cloudinary.com/demo/image/upload/v1/productos/{i:05d}.webp",
                precio_lista=0, precio_oferta=0, stock_minimo=0, unidad_medida="UN", peso=0, iva=21,
                venta_minima=1, slug="", sku=f"{i:05d}X22XS", modelo=f"{i:05d}X22XS",
            ))
        database.productos.docs = docs  # carga directa (más rápida que insert_one)
        for doc in database.productos.docs:
            doc["_id"] = ObjectId()

        cliente = TestClient(main.app)
        with patch.object(producto_routes, "db", database):
            inicio = time.perf_counter()
            r = cliente.get("/productos/listado", headers={"Accept-Encoding": "gzip"})
            demora = time.perf_counter() - inicio
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual(datos["total"], 25000)
        self.assertEqual(len(datos["items"]), 24)
        crudo = len(r.content)  # httpx ya descomprimió
        comprimido = len(gzip.compress(r.content))
        self.assertEqual(r.headers.get("content-encoding"), "gzip")

        # Referencia: lo que pesaba el catálogo completo sin paginar.
        completo = len(json.dumps(
            [{**d, "_id": str(d["_id"])} for d in database.productos.docs], ensure_ascii=False
        ).encode())

        print(
            f"\n[medición] 25.000 productos — /productos/listado página 1: {crudo:,} bytes JSON, "
            f"~{comprimido:,} bytes con gzip (servidor en memoria: {demora:.2f} s). "
            f"Catálogo completo sin paginar: {completo:,} bytes."
        )
        self.assertLess(crudo, 40_000)
        self.assertLess(comprimido, 8_000)
        self.assertGreater(completo / crudo, 200)


class MigracionPaginacionTests(unittest.TestCase):
    def test_simulacion_idempotente_y_respeta_indices_con_otro_nombre(self):
        database = BaseMemoria()
        database.productos.insert_one({"codigo": "A"})
        database.productos.create_index([("codigo", 1)], name="codigo_unico")
        simuladas = migracion_paginacion.crear_indices(database, aplicar=False)
        self.assertEqual(len(simuladas), len(migracion_paginacion.INDICES) - 1)
        self.assertNotIn("productos.codigo_1", simuladas)
        self.assertEqual(set(database.productos.index_information()), {"_id_", "codigo_unico"})
        migracion_paginacion.crear_indices(database, aplicar=True)
        self.assertEqual(migracion_paginacion.crear_indices(database, aplicar=True), [])


if __name__ == "__main__":
    unittest.main()


class SugerenciasAdminTests(unittest.TestCase):
    def setUp(self):
        self.db = base_catalogo()
        self.db.clientes.insert_one({"email": "admin@rapel.test", "rol": "ADMIN", "activo": True})
        self.db.clientes.insert_one({"email": "cliente@rapel.test", "rol": "CLIENTE", "activo": True, "tipo": "B2C"})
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

    def test_requiere_admin(self):
        self.assertIn(self.cliente.get("/productos/admin/sugerencias", params={"q": "am"}).status_code, (401, 403))
        cliente = {"Authorization": f"Bearer {create_token('cliente@rapel.test')}"}
        self.assertEqual(self.cliente.get("/productos/admin/sugerencias", params={"q": "am"}, headers=cliente).status_code, 403)

    def test_codigo_exacto_primero_y_sin_acentos(self):
        self.db.productos.insert_one(_producto("XEMYH1350", "Repuesto EMYH1350 carbón", "Repuestos", "EMTOP", 900))
        r = self.cliente.get("/productos/admin/sugerencias", params={"q": "emyh1350", "estado": "todos"}, headers=self.admin())
        self.assertEqual(r.status_code, 200)
        codigos = [p["codigo"] for p in r.json()["items"]]
        self.assertEqual(codigos[0], "EMYH1350")
        self.assertIn("XEMYH1350", codigos)
        # Sin acentos: "bateria" encuentra "Batería".
        r = self.cliente.get("/productos/admin/sugerencias", params={"q": "bateria"}, headers=self.admin())
        self.assertEqual([p["codigo"] for p in r.json()["items"]], ["EBPK2001"])
        # El panel ve el precio base y el coeficiente.
        self.assertIn("precio_base", r.json()["items"][0])

    def test_texto_corto_y_limite(self):
        r = self.cliente.get("/productos/admin/sugerencias", params={"q": "a"}, headers=self.admin())
        self.assertEqual(r.json()["items"], [])
        r = self.cliente.get("/productos/admin/sugerencias", params={"q": "a", "limite": 50}, headers=self.admin())
        self.assertEqual(r.status_code, 422)
        for i in range(30):
            self.db.productos.insert_one(_producto(f"Z{i:03d}", f"Llave combinada {i} mm", "Herramientas", "EMTOP", 1000 + i))
        r = self.cliente.get("/productos/admin/sugerencias", params={"q": "llave", "limite": 7}, headers=self.admin())
        self.assertEqual(len(r.json()["items"]), 7)

    def test_no_choca_con_la_ficha(self):
        self.assertEqual(self.cliente.get("/productos/T100").json()["codigo"], "T100")


class PuntajeSugerenciaTests(unittest.TestCase):
    def test_orden(self):
        p = catalogo_service.puntaje_sugerencia
        self.assertEqual(p({"codigo": "T100", "nombre": "Taladro"}, "t100"), 0)
        self.assertEqual(p({"codigo": "T1000", "nombre": "Taladro"}, "T100"), 1)
        self.assertEqual(p({"codigo": "X", "nombre": "Taladro percutor"}, "tala"), 2)
        self.assertEqual(p({"codigo": "X", "nombre": "Kit de taladro"}, "tala"), 3)
        self.assertEqual(p({"codigo": "X", "nombre": "Kit", "marca": "Bosch"}, "bos"), 4)
        self.assertEqual(p({"codigo": "X", "nombre": "Kit", "descripcion": "bosch"}, "osc"), 5)
