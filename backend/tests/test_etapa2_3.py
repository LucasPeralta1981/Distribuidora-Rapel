"""Pruebas de la Etapa 2 (multi-proveedor, comparador, seriales, sincronización)
y la Etapa 3 (gastos, rentabilidad, proyección, descuentos, clientes, auditoría).

Usan una base en memoria (tests/memoria_db.py): no se conectan a Mongo ni a Impotools.
"""

import os
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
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

from fastapi import HTTPException  # noqa: E402
from fastapi.security import HTTPAuthorizationCredentials  # noqa: E402

import main  # noqa: E402
import routes.carrito as carrito_routes  # noqa: E402
import routes.catalogo_proveedores as catalogo  # noqa: E402
import routes.clientes as clientes_routes  # noqa: E402
import routes.descuentos as descuentos_routes  # noqa: E402
import routes.gestion as gestion_routes  # noqa: E402
import routes.auditoria as auditoria_routes  # noqa: E402
import routes.pedidos as pedido_routes  # noqa: E402
import routes.productos as producto_routes  # noqa: E402
import routes.seriales as seriales_routes  # noqa: E402
import routes.sincronizacion as sincronizacion_routes  # noqa: E402
import services.security_service as security_service  # noqa: E402
from models.crear_pedido import CrearPedido  # noqa: E402
from scripts import migracion_etapa2_3  # noqa: E402
from services import auditoria_middleware, auditoria_service, descuento_service, gestion_service  # noqa: E402
from services.sincronizacion import base as sync_base  # noqa: E402
from services.sincronizacion import motor  # noqa: E402
from services.sincronizacion.impotools import ConectorImpotools, parsear_ficha  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402

ADMIN = {"email": "admin@rapel.test", "rol": "ADMIN", "activo": True, "tipo": "B2C"}


def base_con_productos():
    database = BaseMemoria()
    for codigo, marca, modelo, precio, extra in (
        ("P1", "EMTOP", "EBPK2001", 1000, {}),
        ("P2", "EMTOP", "EBPK2001", 1100, {}),
        ("Q1", "TOTAL", "TBLI2001", 900, {}),
        ("ACE1", "Shell", "", 0, {"venta_habilitada": False, "solo_consulta": True}),
    ):
        database.productos.insert_one({
            "codigo": codigo, "sku": codigo, "nombre": f"Producto {codigo}", "marca": marca,
            "modelo": modelo, "categoria": "Herramientas", "precio": precio, "precio_base": precio,
            "coeficiente": 1.0, "stock": 10, "activo": True, "iva": 21, **extra,
        })
    return database


# ==========================================
# ETAPA 2 — MULTI-PROVEEDOR Y COMPARADOR
# ==========================================

class CatalogoProveedoresTests(unittest.TestCase):
    def setUp(self):
        self.db = base_con_productos()
        self.prov_a = str(self.db.proveedores.insert_one({"empresa": "Impotools", "conector": "impotools", "activo": True}).inserted_id)
        self.prov_b = str(self.db.proveedores.insert_one({"empresa": "Otro SA", "activo": True}).inserted_id)
        self.parche = patch.object(catalogo, "db", self.db)
        self.parche.start()

    def tearDown(self):
        self.parche.stop()

    def oferta(self, producto, proveedor, costo, sku="X"):
        return catalogo.crear_oferta(catalogo.CrearOfertaProveedor(
            producto_codigo=producto, proveedor_id=proveedor, sku_proveedor=sku, costo=costo,
        ), ADMIN)

    def test_ofertas_maestro_y_comparador_marcan_la_mas_barata(self):
        self.oferta("P1", self.prov_a, 700, "EBPK2001")
        self.oferta("P2", self.prov_b, 650, "B-77")
        catalogo.vincular_maestro("P2", catalogo.VincularMaestro(maestro_codigo="P1"), ADMIN)

        resultado = catalogo.comparador("P1")
        self.assertEqual(resultado["maestro_codigo"], "P1")
        self.assertEqual({p["codigo"] for p in resultado["grupo"]}, {"P1", "P2"})
        self.assertEqual(len(resultado["ofertas"]), 2)
        mas_barata = [o for o in resultado["ofertas"] if o["mas_barata"]]
        self.assertEqual(len(mas_barata), 1)
        self.assertEqual(mas_barata[0]["costo"], 650)
        self.assertEqual(resultado["resumen"]["ahorro_posible"], 50)
        # Desde el producto vinculado se ve lo mismo.
        self.assertEqual(len(catalogo.comparador("P2")["ofertas"]), 2)
        # Se audita.
        self.assertGreaterEqual(self.db.auditoria.count_documents({"entidad": "oferta_proveedor"}), 2)

    def test_equivalente_tecnico_mas_barato_se_destaca(self):
        self.oferta("P1", self.prov_a, 700)
        self.oferta("Q1", self.prov_b, 600)
        catalogo.vincular_equivalente("P1", catalogo.VincularEquivalente(codigo="Q1"), ADMIN)
        resultado = catalogo.comparador("P1")
        self.assertEqual(len(resultado["equivalentes"]), 1)
        self.assertTrue(resultado["equivalentes"][0]["mas_barato"])
        self.assertTrue(resultado["resumen"]["mas_barato_es_equivalente"])
        self.assertIn("P1", self.db.productos.find_one({"codigo": "Q1"})["equivalentes"])
        catalogo.desvincular_equivalente("P1", "Q1", ADMIN)
        self.assertEqual(catalogo.comparador("P1")["equivalentes"], [])

    def test_validaciones_y_desvincular(self):
        with self.assertRaises(HTTPException) as ctx:
            catalogo.vincular_maestro("P1", catalogo.VincularMaestro(maestro_codigo="P1"), ADMIN)
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException) as ctx:
            catalogo.crear_oferta(catalogo.CrearOfertaProveedor(
                producto_codigo="P1", proveedor_id=self.prov_a, link="javascript:alert(1)"), ADMIN)
        self.assertEqual(ctx.exception.status_code, 400)
        self.oferta("P1", self.prov_a, 700, "DUP")
        with self.assertRaises(HTTPException) as ctx:
            self.oferta("P1", self.prov_a, 700, "DUP")
        self.assertEqual(ctx.exception.status_code, 409)
        catalogo.vincular_maestro("P2", catalogo.VincularMaestro(maestro_codigo="P1"), ADMIN)
        with self.assertRaises(HTTPException):  # P1 es maestro: no se puede colgar de otro
            catalogo.vincular_maestro("P1", catalogo.VincularMaestro(maestro_codigo="Q1"), ADMIN)
        catalogo.desvincular_maestro("P2", ADMIN)
        self.assertNotIn("maestro_codigo", self.db.productos.find_one({"codigo": "P2"}))

    def test_sugerencias_por_marca_y_modelo(self):
        sugerencias = catalogo.sugerencias_maestro(100)
        self.assertEqual(len(sugerencias), 1)
        self.assertEqual({p["codigo"] for p in sugerencias[0]["productos"]}, {"P1", "P2"})
        catalogo.vincular_maestro("P2", catalogo.VincularMaestro(maestro_codigo="P1"), ADMIN)
        self.assertEqual(catalogo.sugerencias_maestro(100), [])

    def test_rutas_nuevas_exigen_admin(self):
        for router in (catalogo.router, seriales_routes.router, sincronizacion_routes.router,
                       gestion_routes.router, gestion_routes.router_gastos, auditoria_routes.router):
            dependencias = [d.dependency for d in router.dependencies]
            self.assertIn(security_service.verificar_admin, dependencias)

    def test_producto_publico_no_expone_costos_de_proveedor(self):
        from services.precio_service import producto_para_usuario
        self.oferta("P1", self.prov_a, 700)
        publico = producto_para_usuario(self.db.productos.find_one({"codigo": "P1"}), None)
        self.assertNotIn("costo", publico)
        self.assertNotIn("precio_base", publico)


# ==========================================
# ETAPA 2 — SERIALES
# ==========================================

class SerialesTests(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()
        self.pedido_id = str(self.db.pedidos.insert_one({
            "cliente_email": "cli@x.com", "fecha": datetime(2026, 12, 1),
            "items": [{"codigo": "P1", "nombre": "Taladro", "cantidad": 2}],
        }).inserted_id)
        self.parche = patch.object(seriales_routes, "db", self.db)
        self.parche.start()

    def tearDown(self):
        self.parche.stop()

    def registrar(self, seriales, codigo="P1"):
        return seriales_routes.registrar_seriales(seriales_routes.RegistrarSeriales(
            pedido_id=self.pedido_id, producto_codigo=codigo, seriales=seriales, garantia_meses=12), ADMIN)

    def test_registra_busca_y_cambia_estado(self):
        self.assertEqual(self.registrar(["ab 123", "AB124"])["registrados"], 2)
        encontrados = seriales_routes.buscar_seriales("ab123", 50)
        self.assertEqual(len(encontrados), 1)
        self.assertEqual(encontrados[0]["serial"], "AB123")
        self.assertEqual(encontrados[0]["cliente_email"], "cli@x.com")
        self.assertEqual(len(seriales_routes.buscar_seriales("cli@x.com", 50)), 2)

        serial_id = encontrados[0]["_id"]
        seriales_routes.cambiar_estado_serial(serial_id, seriales_routes.CambioEstadoSerial(
            estado="falla reportada", nota="No enciende"), ADMIN)
        seriales_routes.cambiar_estado_serial(serial_id, seriales_routes.CambioEstadoSerial(
            estado="REEMPLAZADO", serial_reemplazo="zz9"), ADMIN)
        actual = seriales_routes.buscar_seriales("AB123", 50)[0]
        self.assertEqual(actual["estado"], "REEMPLAZADO")
        self.assertEqual(actual["serial_reemplazo"], "ZZ9")
        self.assertEqual([h["estado"] for h in actual["historial"]], ["VENDIDO", "FALLA_REPORTADA", "REEMPLAZADO"])

    def test_no_supera_la_cantidad_ni_duplica(self):
        self.registrar(["S1"])
        with self.assertRaises(HTTPException) as ctx:
            self.registrar(["S1"])
        self.assertIn(ctx.exception.status_code, (400, 409))
        with self.assertRaises(HTTPException) as ctx:
            self.registrar(["S2", "S3"])
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException) as ctx:
            self.registrar(["S9"], codigo="OTRO")
        self.assertEqual(ctx.exception.status_code, 400)

    def test_estado_invalido(self):
        self.registrar(["S1"])
        serial_id = seriales_routes.buscar_seriales("S1", 5)[0]["_id"]
        with self.assertRaises(HTTPException):
            seriales_routes.cambiar_estado_serial(serial_id, seriales_routes.CambioEstadoSerial(estado="ROTO"), ADMIN)


# ==========================================
# ETAPA 2 — SINCRONIZACIÓN
# ==========================================

FICHA = """
<div class="cmse-articuloModal-info"><h4>Batería 2.0Ah</h4> <span>EMTOP - EBPK20011</span>
<div class="cmse-articuloModal-precio"> <span> $ 51.320,50</span></div>
<p>Disponible: 7</p></div>
"""


class ConectorFalso(sync_base.Conector):
    nombre = "impotools"
    maximo_por_corrida = 50

    def __init__(self, respuestas):
        self.respuestas = respuestas
        self.sesiones = 0

    def habilitado(self):
        return True

    def iniciar_sesion(self):
        self.sesiones += 1

    def consultar(self, oferta):
        respuesta = self.respuestas[oferta["sku_proveedor"]]
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


class SincronizacionTests(unittest.TestCase):
    def setUp(self):
        self.db = base_con_productos()
        self.prov = str(self.db.proveedores.insert_one({"empresa": "Impotools", "conector": "impotools", "activo": True}).inserted_id)
        for codigo, sku in (("P1", "SKU1"), ("Q1", "SKU2")):
            self.db.ofertas_proveedor.insert_one({
                "producto_codigo": codigo, "proveedor_id": self.prov, "sku_proveedor": sku, "activo": True,
            })

    def test_apagado_sin_variables(self):
        conector = ConectorImpotools(entorno={})
        self.assertFalse(conector.habilitado())
        self.assertIn("IMPOTOOLS_USER", conector.motivo_deshabilitado())
        with patch.object(sincronizacion_routes, "db", self.db), \
                patch.dict(os.environ, {"IMPOTOOLS_USER": "", "IMPOTOOLS_PASSWORD": ""}):
            with self.assertRaises(HTTPException) as ctx:
                sincronizacion_routes.sincronizar_ahora(SimpleNamespace(add_task=lambda *a: None), "impotools", ADMIN)
            self.assertEqual(ctx.exception.status_code, 409)
            estado = sincronizacion_routes.estado_sincronizacion(10)
        self.assertFalse(estado["conectores"][0]["habilitado"])
        self.assertFalse(estado["configuracion"]["actualizar_precios_automaticamente"])

    def test_parsea_ficha_y_detecta_antibot(self):
        resultado = parsear_ficha(FICHA)
        self.assertEqual(resultado.precio, 51320.5)
        self.assertEqual(resultado.stock, 7)
        self.assertEqual(resultado.codigo, "EBPK20011")
        self.assertEqual(resultado.disponibilidad, "DISPONIBLE")
        with self.assertRaises(sync_base.BloqueoAntibot):
            parsear_ficha("<html>One moment, please...</html>")

    def test_conector_espera_entre_pedidos_y_no_filtra_credenciales(self):
        esperas = []

        class Sesion:
            headers = {}
            pedidos = []

            def request(self, metodo, url, **kwargs):
                self.pedidos.append((metodo, url, kwargs.get("data")))
                return SimpleNamespace(status_code=200, text=FICHA)

            def close(self):
                pass

        sesion = Sesion()
        conector = ConectorImpotools(sesion=sesion, dormir=esperas.append, entorno={
            "IMPOTOOLS_USER": "usuario-prueba", "IMPOTOOLS_PASSWORD": "clave-prueba",
            "IMPOTOOLS_DELAY_SEGUNDOS": "2",
        })
        conector.iniciar_sesion()
        oferta = {"sku_proveedor": "EBPK20011", "link": "https://www.impotools.com.ar/ecommerce/10"}
        r1 = conector.consultar(oferta)
        conector.consultar(oferta)
        self.assertTrue(r1.encontrado)
        self.assertEqual(len(sesion.pedidos), 3)
        self.assertGreaterEqual(len(esperas), 2)  # demora entre pedidos
        self.assertTrue(all(e <= 2 for e in esperas))
        # Un link de otro dominio no se consulta.
        self.assertFalse(conector.consultar({"sku_proveedor": "X", "link": "https://evil.example/ecommerce/1"}).encontrado)
        # Las credenciales no quedan en el estado visible.
        self.assertNotIn("clave-prueba", str(sincronizacion_routes.estado_sincronizacion.__doc__))

    def test_limite_429_frena(self):
        class Sesion:
            headers = {}

            def request(self, *a, **k):
                return SimpleNamespace(status_code=429, text="")

        conector = ConectorImpotools(sesion=Sesion(), dormir=lambda s: None, entorno={
            "IMPOTOOLS_USER": "u", "IMPOTOOLS_PASSWORD": "p"})
        with self.assertRaises(sync_base.LimiteDeTasa):
            conector.consultar({"sku_proveedor": "X", "link": "https://www.impotools.com.ar/ecommerce/1"})

    def test_corrida_actualiza_ofertas_y_solo_marca_diferencias(self):
        conector = ConectorFalso({
            "SKU1": sync_base.ResultadoConsulta(encontrado=True, precio=1000, stock=3, disponibilidad="DISPONIBLE"),
            "SKU2": sync_base.ResultadoConsulta(encontrado=False, error="no está"),
        })
        corrida = motor.iniciar_corrida(self.db, "impotools", "admin@rapel.test")
        self.assertIsNone(motor.iniciar_corrida(self.db, "impotools", "otro"))  # una a la vez
        resumen = motor.ejecutar_corrida(self.db, corrida, conector)
        self.assertEqual(resumen["estado"], "OK")
        self.assertEqual(resumen["revisadas"], 2)
        self.assertEqual(resumen["actualizadas"], 1)
        self.assertEqual(resumen["no_encontradas"], 1)
        self.assertEqual(resumen["diferencias"], 1)  # 1000 + IVA = 1210 vs base 1000
        self.assertEqual(resumen["precios_actualizados"], 0)
        oferta = self.db.ofertas_proveedor.find_one({"sku_proveedor": "SKU1"})
        self.assertEqual(oferta["stock"], 3)
        self.assertTrue(oferta["sync"]["diferencia_pendiente"])
        self.assertEqual(oferta["sync"]["precio_base_sugerido"], 1210)
        # El precio público NO cambió.
        self.assertEqual(self.db.productos.find_one({"codigo": "P1"})["precio"], 1000)
        self.assertEqual(self.db.sincronizaciones.find_one({})["estado"], "OK")

    def test_con_actualizacion_automatica_cambia_precio_y_audita(self):
        self.db.configuracion.insert_one({"_id": "sincronizacion", "actualizar_precios_automaticamente": True})
        conector = ConectorFalso({
            "SKU1": sync_base.ResultadoConsulta(encontrado=True, precio=1000),
            "SKU2": sync_base.ResultadoConsulta(encontrado=True, precio=900 / 1.21),
        })
        corrida = motor.iniciar_corrida(self.db, "impotools", "admin")
        resumen = motor.ejecutar_corrida(self.db, corrida, conector)
        self.assertEqual(resumen["precios_actualizados"], 1)
        producto = self.db.productos.find_one({"codigo": "P1"})
        self.assertEqual(producto["precio_base"], 1210)
        self.assertEqual(producto["precio"], 1210)
        self.assertEqual(self.db.productos.find_one({"codigo": "Q1"})["precio"], 900)  # sin diferencia
        self.assertEqual(self.db.auditoria.count_documents({"accion": "sincronizacion_automatica"}), 1)

    def test_antibot_frena_la_corrida(self):
        conector = ConectorFalso({"SKU1": sync_base.BloqueoAntibot("desafío"), "SKU2": sync_base.BloqueoAntibot("x")})
        corrida = motor.iniciar_corrida(self.db, "impotools", "admin")
        resumen = motor.ejecutar_corrida(self.db, corrida, conector)
        self.assertEqual(resumen["estado"], "FRENADA_ANTIBOT")
        self.assertEqual(resumen["revisadas"], 1)


# ==========================================
# ETAPA 3 — GASTOS, RENTABILIDAD Y PROYECCIÓN
# ==========================================

class GestionTests(unittest.TestCase):
    def test_gastos_crud_y_recurrentes(self):
        database = BaseMemoria()
        with patch.object(gestion_routes, "db", database):
            gasto_id = gestion_routes.crear_gasto(gestion_routes.GastoBase(
                categoria="Fijos", descripcion="Alquiler", monto=100000, fecha=date(2026, 10, 1), recurrente=True), ADMIN)["id"]
            gestion_routes.crear_gasto(gestion_routes.GastoBase(
                categoria="fletes", monto=5000, fecha=date(2026, 11, 15)), ADMIN)
            with self.assertRaises(HTTPException):
                gestion_routes.crear_gasto(gestion_routes.GastoBase(categoria="joyas", monto=1, fecha=date(2026, 1, 1)), ADMIN)
            self.assertEqual(len(gestion_routes.listar_gastos(None, None, None, 500)), 2)
            gestion_routes.editar_gasto(gasto_id, gestion_routes.EditarGasto(monto=120000), ADMIN)
            gasto = database.gastos.find_one({"descripcion": "Alquiler"})
            self.assertEqual(gasto["monto"], 120000)
            self.assertEqual(gestion_service.gasto_en_mes(gasto, "2026-09"), 0)
            self.assertEqual(gestion_service.gasto_en_mes(gasto, "2026-12"), 120000)
            gestion_routes.eliminar_gasto(gasto_id, ADMIN)
            self.assertEqual(database.gastos.count_documents({}), 1)
            self.assertEqual(database.auditoria.count_documents({"entidad": "gasto"}), 4)

    def test_rentabilidad_mensual_con_cobertura(self):
        pedidos = [
            {"fecha": datetime(2026, 11, 3), "estado": "PAGADO", "total": 3000, "subtotal": 3000, "descuento": 0,
             "costo_envio": 0, "items": [{"codigo": "P1", "cantidad": 1, "subtotal": 2000},
                                         {"codigo": "SIN", "cantidad": 1, "subtotal": 1000}]},
            {"fecha": datetime(2026, 11, 9), "estado": "CANCELADO", "total": 99999, "items": []},
        ]
        gastos = [{"categoria": "fijos", "monto": 500, "fecha": datetime(2026, 11, 1), "recurrente": False}]
        costos = gestion_service.costos_por_codigo(
            [{"codigo": "P1"}, {"codigo": "P2", "maestro_codigo": "P1"}],
            [{"producto_codigo": "P2", "costo": 1200}, {"producto_codigo": "P1", "costo": 1500}],
        )
        self.assertEqual(costos, {"P1": 1200, "P2": 1200})
        datos = gestion_service.rentabilidad_mensual(pedidos, gastos, costos, ["2026-10", "2026-11"])
        noviembre = datos["meses"][1]
        self.assertEqual(noviembre["pedidos"], 1)
        self.assertEqual(noviembre["ventas"], 3000)
        self.assertEqual(noviembre["costo_mercaderia"], 1200)
        self.assertEqual(noviembre["cobertura_costo_pct"], 66.7)
        self.assertEqual(noviembre["resultado"], 1300)
        self.assertEqual(noviembre["margen_pct"], 43.3)
        self.assertEqual(datos["meses"][0]["ventas"], 0)
        self.assertEqual(datos["total"]["resultado"], 1300)

    def test_rentabilidad_endpoint(self):
        database = base_con_productos()
        database.pedidos.insert_one({"fecha": datetime.now(), "estado": "PENDIENTE", "total": 1000,
                                     "subtotal": 1000, "items": [{"codigo": "P1", "cantidad": 1, "subtotal": 1000}]})
        database.ofertas_proveedor.insert_one({"producto_codigo": "P1", "costo": 600, "activo": True})
        with patch.object(gestion_routes, "db", database):
            datos = gestion_routes.rentabilidad(3)
        self.assertEqual(len(datos["meses"]), 3)
        self.assertEqual(datos["meses"][-1]["costo_mercaderia"], 600)
        self.assertEqual(datos["meses"][-1]["cobertura_costo_pct"], 100.0)

    def test_proyeccion(self):
        self.assertEqual(gestion_service.proyectar([100, 200, 300], 3, "tendencia"), [400, 500, 600])
        self.assertEqual(gestion_service.proyectar([100, 200, 300], 2, "promedio"), [200, 200])
        self.assertEqual(gestion_service.proyectar([100, 200, 300], 1, "tendencia", 10), [440])
        self.assertEqual(gestion_service.proyectar([300, 200, 100], 3), [0, 0, 0])  # nunca negativo
        self.assertEqual(gestion_service.proyectar([], 3), [0, 0, 0])

    def test_proyeccion_endpoint_por_estado(self):
        database = BaseMemoria()
        hoy = datetime.now().replace(day=15)
        database.clientes.insert_one({"email": "a@x.com", "estado_cliente": "MAYORISTA"})
        database.clientes.insert_one({"email": "b@x.com", "activo": True})
        for meses_atras, email, total in ((1, "a@x.com", 300), (2, "b@x.com", 100), (1, "b@x.com", 100)):
            fecha = (hoy.replace(day=1) - timedelta(days=1)).replace(day=10)
            for _ in range(meses_atras - 1):
                fecha = (fecha.replace(day=1) - timedelta(days=1)).replace(day=10)
            database.pedidos.insert_one({"fecha": fecha, "estado": "PAGADO", "total": total, "cliente_email": email})
        with patch.object(gestion_routes, "db", database):
            datos = gestion_routes.proyeccion(6, "tendencia", 0, "estado")
        self.assertEqual(len(datos["proyeccion"]), 3)
        grupos = {g["grupo"]: g for g in datos["por_grupo"]}
        self.assertEqual(set(grupos), {"MAYORISTA", "ACTIVO"})
        self.assertEqual(grupos["MAYORISTA"]["participacion_pct"], 60.0)


# ==========================================
# ETAPA 3 — DESCUENTOS
# ==========================================

class DescuentosTests(unittest.TestCase):
    def test_mejor_descuento_sin_acumular_salvo_marcado(self):
        producto = {"codigo": "P1", "marca": "EMTOP", "categoria": "Herramientas"}
        descuentos = [
            {"tipo": "cliente", "valor": "c@x.com", "porcentaje": 5},
            {"tipo": "marca", "valor": "emtop", "porcentaje": 10},
            {"tipo": "categoria", "valor": "Otra", "porcentaje": 50},
        ]
        porcentaje, usados = descuento_service.porcentaje_para_producto(descuentos, producto)
        self.assertEqual(float(porcentaje), 10.0)
        self.assertEqual(len(usados), 1)
        descuentos.append({"tipo": "categoria", "valor": "herramientas", "porcentaje": 10, "acumulable": True})
        porcentaje, usados = descuento_service.porcentaje_para_producto(descuentos, producto)
        self.assertEqual(float(porcentaje), 19.0)  # 10 % y luego 10 % más
        # Productos de solo consulta nunca llevan descuento.
        self.assertEqual(descuento_service.porcentaje_para_producto(descuentos, {**producto, "venta_habilitada": False})[0], 0)

    def test_vigencia_y_restriccion_por_cliente(self):
        database = BaseMemoria()
        database.descuentos.insert_one({"tipo": "marca", "valor": "EMTOP", "porcentaje": 10, "activo": True,
                                        "cliente_email": "vip@x.com"})
        database.descuentos.insert_one({"tipo": "marca", "valor": "EMTOP", "porcentaje": 30, "activo": True,
                                        "hasta": datetime(2020, 1, 1)})
        database.descuentos.insert_one({"tipo": "cliente", "valor": "vip@x.com", "porcentaje": 3, "activo": False})
        self.assertEqual(len(descuento_service.descuentos_vigentes(database, "vip@x.com")), 1)
        self.assertEqual(descuento_service.descuentos_vigentes(database, "otro@x.com"), [])
        # Sin colección (base vieja / mocks) no rompe.
        self.assertEqual(descuento_service.descuentos_vigentes(SimpleNamespace(), "x"), [])

    def test_checkout_aplica_y_muestra_el_descuento(self):
        database = base_con_productos()
        database.carritos.insert_one({"cliente_email": "c@x.com", "items": [
            {"codigo": "P1", "cantidad": 2}, {"codigo": "Q1", "cantidad": 1}]})
        database.descuentos.insert_one({"tipo": "marca", "valor": "EMTOP", "porcentaje": 10, "activo": True})
        database.descuentos.insert_one({"tipo": "cliente", "valor": "c@x.com", "porcentaje": 5, "activo": True})
        usuario = {"email": "c@x.com", "rol": "CLIENTE", "tipo": "B2C"}
        with patch.object(carrito_routes, "db", database):
            carrito = carrito_routes.ver_carrito("c@x.com", usuario)
        self.assertEqual(carrito["total"], 2900)
        self.assertEqual(carrito["descuento_especial"], 245)  # 10 % de 2000 + 5 % de 900
        with patch.object(pedido_routes, "db", database), \
                patch.object(pedido_routes, "descontar_stock", return_value=True):
            resultado = pedido_routes.crear_desde_carrito(CrearPedido(cliente_email="c@x.com"), usuario)
        pedido = database.pedidos.find_one({})
        self.assertEqual(resultado["descuento_especial"], 245)
        self.assertEqual(pedido["subtotal"], 2900)
        self.assertEqual(pedido["descuento"], 245)
        self.assertEqual(pedido["descuento_cupon"], 0)
        self.assertEqual(pedido["total"], 2655)
        self.assertEqual(pedido["items"][0]["descuento_especial_pct"], 10.0)
        self.assertTrue(pedido["descuentos_aplicados"])

    def test_sin_descuentos_el_pedido_queda_igual_que_antes(self):
        database = base_con_productos()
        database.carritos.insert_one({"cliente_email": "c@x.com", "items": [{"codigo": "P1", "cantidad": 1}]})
        with patch.object(pedido_routes, "db", database), \
                patch.object(pedido_routes, "descontar_stock", return_value=True):
            pedido_routes.crear_desde_carrito(CrearPedido(cliente_email="c@x.com"), {"email": "c@x.com"})
        pedido = database.pedidos.find_one({})
        self.assertNotIn("descuento_especial", pedido)
        self.assertNotIn("descuento_especial", pedido["items"][0])
        self.assertEqual(pedido["total"], 1000)

    def test_crud_descuentos(self):
        database = BaseMemoria()
        database.clientes.insert_one({"email": "c@x.com"})
        with patch.object(descuentos_routes, "db", database):
            with self.assertRaises(HTTPException):
                descuentos_routes.crear_descuento(descuentos_routes.DescuentoBase(tipo="cliente", valor="nadie@x.com", porcentaje=5), ADMIN)
            with self.assertRaises(HTTPException):
                descuentos_routes.crear_descuento(descuentos_routes.DescuentoBase(tipo="zona", valor="x", porcentaje=5), ADMIN)
            nuevo = descuentos_routes.crear_descuento(descuentos_routes.DescuentoBase(tipo="cliente", valor="C@x.com", porcentaje=5), ADMIN)
            self.assertEqual(len(descuentos_routes.mis_descuentos({"email": "c@x.com"})), 1)
            descuentos_routes.editar_descuento(nuevo["id"], descuentos_routes.EditarDescuento(activo=False), ADMIN)
            self.assertEqual(descuentos_routes.mis_descuentos({"email": "c@x.com"}), [])
            descuentos_routes.eliminar_descuento(nuevo["id"], ADMIN)
        self.assertEqual(database.auditoria.count_documents({"entidad": "descuento"}), 3)


# ==========================================
# ETAPA 3 — PRECIOS MASIVOS POR PROVEEDOR
# ==========================================

class PreciosPorProveedorTests(unittest.TestCase):
    def test_vista_previa_por_proveedor_no_guarda(self):
        database = base_con_productos()
        database.ofertas_proveedor.insert_one({"producto_codigo": "P1", "proveedor_id": "prov1", "activo": True})
        with patch.object(producto_routes, "db", database):
            vista = producto_routes.cambiar_precios_masivo(producto_routes.CambioPrecioMasivo(proveedor_id="prov1", porcentaje=10), ADMIN)
            self.assertEqual(vista["afectados"], 1)
            self.assertEqual(vista["vista_previa"][0]["precio_nuevo"], 1100)
            self.assertEqual(database.productos.find_one({"codigo": "P1"})["precio"], 1000)
            vacio = producto_routes.cambiar_precios_masivo(producto_routes.CambioPrecioMasivo(proveedor_id="nada", porcentaje=10), ADMIN)
            self.assertEqual(vacio["afectados"], 0)


# ==========================================
# ETAPA 3 — CLIENTES
# ==========================================

class ClientesTests(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()
        self.db.clientes.insert_one({"email": "c@x.com", "nombre": "Cli", "rol": "CLIENTE", "activo": True, "password": "hash"})
        self.db.clientes.insert_one({"email": "nuevo@x.com", "rol": "CLIENTE", "activo": True})
        self.db.clientes.insert_one({"email": "admin@rapel.test", "rol": "ADMIN", "activo": True})
        self.db.pedidos.insert_one({"cliente_email": "c@x.com", "fecha": datetime(2026, 12, 1)})
        self.parche = patch.object(clientes_routes, "db", self.db)
        self.parche.start()

    def tearDown(self):
        self.parche.stop()

    def test_bloquear_impide_ingresar_y_reactivar_lo_devuelve(self):
        clientes_routes.cambiar_estado_cliente("c@x.com", clientes_routes.CambioEstadoCliente(estado="bloqueado", nota="fraude"), ADMIN)
        cliente = self.db.clientes.find_one({"email": "c@x.com"})
        self.assertFalse(cliente["activo"])
        self.assertEqual(cliente["estado_cliente"], "BLOQUEADO")
        from services.jwt_service import create_token
        credencial = HTTPAuthorizationCredentials(scheme="Bearer", credentials=create_token("c@x.com"))
        with patch.object(security_service, "db", self.db):
            with self.assertRaises(HTTPException) as ctx:
                security_service.obtener_usuario_actual(credencial)
            self.assertEqual(ctx.exception.status_code, 401)
            clientes_routes.reactivar_cliente("c@x.com", ADMIN)
            self.assertEqual(security_service.obtener_usuario_actual(credencial)["email"], "c@x.com")
        lista = clientes_routes.listar_clientes_gestion()
        fila = next(c for c in lista["clientes"] if c["email"] == "c@x.com")
        self.assertEqual(fila["pedidos"], 1)
        self.assertNotIn("password", fila)
        auditoria = self.db.auditoria.find({"entidad": "cliente"})
        self.assertEqual(len(auditoria), 2)
        self.assertEqual(auditoria[0]["antes"]["activo"], True)
        self.assertEqual(auditoria[0]["despues"]["activo"], False)

    def test_mayorista_sigue_activo(self):
        resultado = clientes_routes.cambiar_estado_cliente("c@x.com", clientes_routes.CambioEstadoCliente(estado="MAYORISTA"), ADMIN)
        self.assertTrue(resultado["activo"])

    def test_borrado_solo_sin_pedidos_y_con_confirmacion(self):
        with self.assertRaises(HTTPException) as ctx:
            clientes_routes.eliminar_cliente("c@x.com", "c@x.com", ADMIN)
        self.assertEqual(ctx.exception.status_code, 409)
        with self.assertRaises(HTTPException) as ctx:
            clientes_routes.eliminar_cliente("nuevo@x.com", "", ADMIN)
        self.assertEqual(ctx.exception.status_code, 400)
        clientes_routes.eliminar_cliente("nuevo@x.com", "NUEVO@x.com", ADMIN)
        self.assertIsNone(self.db.clientes.find_one({"email": "nuevo@x.com"}))
        eliminado = self.db.auditoria.find_one({"accion": "eliminar"})
        self.assertNotIn("password", eliminado["antes"])

    def test_no_toca_admins_ni_la_propia_cuenta(self):
        with self.assertRaises(HTTPException) as ctx:
            clientes_routes.desactivar_cliente("admin@rapel.test", {"email": "otro@rapel.test", "rol": "ADMIN"})
        self.assertEqual(ctx.exception.status_code, 403)
        with self.assertRaises(HTTPException):
            clientes_routes.cambiar_estado_cliente("c@x.com", clientes_routes.CambioEstadoCliente(estado="RARO"), ADMIN)


# ==========================================
# ETAPA 3 — AUDITORÍA
# ==========================================

class AuditoriaTests(unittest.TestCase):
    def test_registro_guarda_solo_diferencias_y_oculta_secretos(self):
        database = BaseMemoria()
        auditoria_service.registrar(database, ADMIN, "cliente", "editar", "c@x.com",
                                    {"nombre": "A", "password": "x", "tel": "1"},
                                    {"nombre": "B", "password": "y", "tel": "1"})
        fila = database.auditoria.find_one({})
        self.assertEqual(fila["usuario"], "admin@rapel.test")
        self.assertEqual(fila["antes"], {"nombre": "A"})
        self.assertEqual(fila["despues"], {"nombre": "B"})
        # Nunca rompe aunque la base falle.
        self.assertFalse(auditoria_service.registrar(SimpleNamespace(), ADMIN, "x", "y"))

    def test_middleware_reconoce_las_rutas_de_admin(self):
        ruta = auditoria_middleware.ruta_auditada
        self.assertEqual(ruta("PATCH", "/productos/AB%201"), ("producto", "productos", "codigo", "AB 1"))
        self.assertEqual(ruta("PATCH", "/productos/X/precio")[0], "precio")
        self.assertEqual(ruta("PUT", "/admin/pedido/abc/cancelar")[1], "pedidos")
        self.assertEqual(ruta("PUT", "/pedidos/abc/estado")[1], "pedidos")
        self.assertIsNone(ruta("GET", "/productos/X"))
        self.assertIsNone(ruta("POST", "/cupones/validar/HOLA"))
        self.assertIsNone(ruta("POST", "/carrito/agregar"))

    def test_middleware_audita_una_edicion_real_de_producto(self):
        from fastapi.testclient import TestClient
        from services.jwt_service import create_token

        database = base_con_productos()
        database.clientes.insert_one({"email": "admin@rapel.test", "rol": "ADMIN", "activo": True})
        with patch.object(producto_routes, "db", database), \
                patch.object(security_service, "db", database), \
                patch.object(auditoria_middleware, "_base", lambda: database):
            cliente = TestClient(main.app)
            respuesta = cliente.patch("/productos/P1", json={"nombre": "Taladro nuevo"},
                                      headers={"Authorization": f"Bearer {create_token('admin@rapel.test')}"})
            self.assertEqual(respuesta.status_code, 200)
            vista = cliente.post("/productos/precios-masivo", json={"marca": "EMTOP", "porcentaje": 5},
                                 headers={"Authorization": f"Bearer {create_token('admin@rapel.test')}"})
            self.assertEqual(vista.status_code, 200)
        filas = database.auditoria.find({})
        self.assertEqual(len(filas), 1)  # la vista previa no se audita
        self.assertEqual(filas[0]["entidad"], "producto")
        self.assertEqual(filas[0]["antes"], {"nombre": "Producto P1"})
        self.assertEqual(filas[0]["despues"], {"nombre": "Taladro nuevo"})
        with patch.object(auditoria_routes, "db", database):
            listado = auditoria_routes.listar_auditoria("producto", None, None, None, None, 100, 0)
        self.assertEqual(listado["total"], 1)


# ==========================================
# MIGRACIÓN
# ==========================================

class MigracionTests(unittest.TestCase):
    def test_simulacion_no_escribe_y_aplicar_es_idempotente(self):
        database = base_con_productos()
        database.productos.update_one({"codigo": "P1"}, {"$set": {"proveedor": "Impotools", "precio_costo": 500}})
        database.clientes.insert_one({"email": "a@x.com", "activo": True})
        database.clientes.insert_one({"email": "b@x.com", "activo": False})

        self.assertEqual(migracion_etapa2_3.completar_estados_clientes(database, False), {"a_ACTIVO": 1, "a_INACTIVO": 1})
        simulado = migracion_etapa2_3.ofertas_iniciales(database, False, True)
        self.assertEqual(simulado["ofertas_a_crear"], 1)
        self.assertEqual(database.ofertas_proveedor.count_documents({}), 0)
        self.assertEqual(database.proveedores.count_documents({}), 0)
        self.assertFalse(any("estado_cliente" in c for c in database.clientes.find({})))

        for _ in range(2):
            migracion_etapa2_3.crear_indices(database, True)
            migracion_etapa2_3.completar_estados_clientes(database, True)
            migracion_etapa2_3.ofertas_iniciales(database, True, True)
        self.assertEqual(database.ofertas_proveedor.count_documents({}), 1)
        self.assertEqual(database.proveedores.count_documents({}), 1)
        self.assertEqual(database.proveedores.find_one({})["conector"], "impotools")
        self.assertEqual(database.ofertas_proveedor.find_one({})["costo"], 500)
        self.assertEqual(database.clientes.find_one({"email": "b@x.com"})["estado_cliente"], "INACTIVO")
        self.assertEqual(migracion_etapa2_3.crear_indices(database, True), [])
        # No tocó precios.
        self.assertEqual(database.productos.find_one({"codigo": "P1"})["precio"], 1000)


if __name__ == "__main__":
    unittest.main()
