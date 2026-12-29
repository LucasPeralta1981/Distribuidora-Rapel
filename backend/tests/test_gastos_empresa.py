"""Gastos de la empresa (admin-hoy, 29/12/2026): alta/edición/baja lógica,
categorías editables, IVA crédito fiscal, gastos fijos mensuales sin duplicar,
resumen del mes, CSV para el contador, comprobante y resultado estimado."""

import unittest
from datetime import date, datetime
from unittest.mock import patch

from bson import ObjectId
from fastapi import HTTPException
from fastapi.testclient import TestClient

from tests import test_etapa4 as e4  # entorno de pruebas
import main  # noqa: E402
import routes.gastos_empresa as g_routes  # noqa: E402
import routes.gestion as gestion_routes  # noqa: E402
from services import gastos_empresa_service as gs  # noqa: E402
from services.security_service import verificar_admin  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402

ADMIN = e4.ADMIN


class GastosEmpresa(unittest.TestCase):
    def setUp(self):
        self.db = BaseMemoria()
        self.parche = patch.object(g_routes, "db", self.db)
        self.parche.start()
        self.parche_gestion = patch.object(gestion_routes, "db", self.db)
        self.parche_gestion.start()
        self.parche_mes = patch.object(g_routes, "_mes_actual", return_value="2026-12")
        self.parche_mes.start()

    def tearDown(self):
        patch.stopall()

    def _crear(self, **kw):
        datos = dict(fecha=date(2026, 12, 5), categoria="internet", proveedor="Duppini", descripcion="Fibra",
                     importe_total=24200, iva=4200, medio_pago="DEBITO_AUTOMATICO")
        datos.update(kw)
        return g_routes.crear(g_routes.GastoNuevo(**datos), ADMIN)["id"]

    def test_categorias_iniciales_y_editables(self):
        nombres = [c["nombre"] for c in g_routes.listar_categorias()["categorias"]]
        self.assertEqual(nombres, ["Internet", "Celular", "Fletes", "Combustible", "Publicidad", "Capacitación",
                                   "IA y herramientas digitales", "Otros"])
        self._crear(categoria="combustible", iva=None, importe_total=50000)
        nuevas = [{"id": "internet", "nombre": "Internet y hosting"}, {"nombre": "Alquiler"}, {"id": "otros", "nombre": "Otros"}]
        r = g_routes.guardar_categorias(g_routes.Categorias(categorias=nuevas), ADMIN)["categorias"]
        por_id = {c["id"]: c for c in r}
        self.assertEqual(por_id["internet"]["nombre"], "Internet y hosting")
        self.assertIn("alquiler", por_id)
        # Combustible estaba en uso: no se borra, queda inactiva.
        self.assertFalse(por_id["combustible"]["activa"])
        with self.assertRaises(HTTPException):
            self._crear(categoria="combustible")
        with self.assertRaises(HTTPException):
            g_routes.guardar_categorias(g_routes.Categorias(categorias=[{"nombre": "A"}, {"nombre": "a"}]), ADMIN)

    def test_alta_resumen_iva_y_auditoria(self):
        self._crear()
        self._crear(categoria="publicidad", proveedor="Meta", descripcion="Campaña", importe_total=30000, iva=None,
                    medio_pago="CREDITO")
        self._crear(fecha=date(2026, 11, 20), importe_total=99999, iva=None)
        r = g_routes.listar("2026-12", usuario=ADMIN)
        self.assertEqual(len(r["gastos"]), 2)
        self.assertEqual(r["resumen"]["total"], 54200)
        self.assertEqual(r["resumen"]["iva_credito_fiscal"], 4200)
        self.assertEqual(r["resumen"]["neto"], 50000)
        self.assertEqual([c["categoria"] for c in r["resumen"]["por_categoria"]], ["publicidad", "internet"])
        self.assertEqual(next(g for g in r["gastos"] if g["categoria"] == "internet")["neto"], 20000)
        self.assertTrue(self.db.auditoria.find_one({"entidad": "gasto", "accion": "crear"}))

    def test_validaciones(self):
        with self.assertRaises(HTTPException):
            self._crear(iva=30000)  # IVA mayor que el total
        with self.assertRaises(HTTPException):
            self._crear(medio_pago="TRUEQUE")
        with self.assertRaises(HTTPException):
            self._crear(categoria="inexistente")
        with self.assertRaises(HTTPException):
            g_routes.listar("2026-13", usuario=ADMIN)

    def test_editar_y_baja_logica(self):
        gasto_id = self._crear()
        g_routes.editar(gasto_id, g_routes.GastoEdicion(importe_total=30250, iva=5250,
                                                         comprobante={"url": "https://res.cloudinary.com/x/f.pdf", "tipo": "pdf"}), ADMIN)
        gasto = self.db.gastos_empresa.find_one({"_id": ObjectId(gasto_id)})
        self.assertEqual((gasto["importe_total"], gasto["iva"], gasto["comprobante"]["tipo"]), (30250, 5250, "pdf"))
        g_routes.editar(gasto_id, g_routes.GastoEdicion(quitar_iva=True, fecha=date(2026, 11, 30)), ADMIN)
        gasto = self.db.gastos_empresa.find_one({"_id": ObjectId(gasto_id)})
        self.assertIsNone(gasto["iva"])
        self.assertEqual(gasto["mes"], "2026-11")
        g_routes.dar_de_baja(gasto_id, "Cargado dos veces", ADMIN)
        self.assertFalse(self.db.gastos_empresa.find_one({"_id": ObjectId(gasto_id)})["activo"])
        self.assertEqual(g_routes.listar("2026-11", usuario=ADMIN)["resumen"]["total"], 0)
        self.assertEqual(len(g_routes.listar("2026-11", incluir_bajas=True, usuario=ADMIN)["gastos"]), 1)
        g_routes.reactivar(gasto_id, ADMIN)
        self.assertEqual(g_routes.listar("2026-11", usuario=ADMIN)["resumen"]["total"], 30250)
        with self.assertRaises(HTTPException):
            g_routes.editar(str(ObjectId()), g_routes.GastoEdicion(descripcion="x"), ADMIN)

    def test_gasto_fijo_mensual_se_genera_sin_duplicar(self):
        fijo = self._crear(fecha=date(2026, 9, 30), fijo_mensual=True, categoria="celular",
                           proveedor="Movistar", importe_total=15000, iva=2603.31)
        r = g_routes.listar("2026-12", usuario=ADMIN)
        self.assertEqual(r["generados"], 3)  # octubre, noviembre y diciembre
        self.assertEqual(g_routes.listar("2026-12", usuario=ADMIN)["generados"], 0)
        self.assertEqual(g_routes.boton_generar("2026-12", ADMIN)["generados"], 0)
        copias = [g for g in self.db.gastos_empresa.docs if g.get("origen_fijo_id") == fijo]
        self.assertEqual(sorted(c["mes"] for c in copias), ["2026-10", "2026-11", "2026-12"])
        noviembre = next(c for c in copias if c["mes"] == "2026-11")
        self.assertEqual(noviembre["fecha"], datetime(2026, 11, 30))
        self.assertFalse(noviembre["fijo_mensual"])
        # Pedir un mes futuro no genera más allá del mes actual.
        g_routes.listar("2027-03", usuario=ADMIN)
        self.assertEqual(len([g for g in self.db.gastos_empresa.docs if g.get("origen_fijo_id") == fijo]), 3)
        # Dejar de ser fijo: no se generan más.
        g_routes.editar(fijo, g_routes.GastoEdicion(fijo_mensual=False), ADMIN)
        with patch.object(g_routes, "_mes_actual", return_value="2027-02"):
            self.assertEqual(g_routes.boton_generar("2027-02", ADMIN)["generados"], 0)
        # Una copia no se puede marcar como fija.
        with self.assertRaises(HTTPException):
            g_routes.editar(str(noviembre["_id"]), g_routes.GastoEdicion(fijo_mensual=True), ADMIN)

    def test_dia_31_en_mes_corto(self):
        self.assertEqual(gs.fecha_en_mes(datetime(2026, 1, 31), "2026-02"), datetime(2026, 2, 28))
        plantilla = {"fijo_mensual": True, "mes": "2026-11", "fecha": datetime(2026, 11, 5)}
        self.assertEqual(gs.meses_a_generar(plantilla, {"2026-12"}, "2027-01"), ["2027-01"])
        self.assertEqual(gs.meses_a_generar(dict(plantilla, activo=False), set(), "2027-01"), [])

    def test_csv_para_el_contador(self):
        self._crear()
        self._crear(categoria="ia", proveedor="OpenAI", descripcion="Suscripción; equipo", importe_total=20000, iva=None,
                    comprobante={"url": "https://res.cloudinary.com/x/a.jpg", "tipo": "imagen"})
        respuesta = g_routes.exportar("2026-12")
        texto = respuesta.body.decode("utf-8")
        self.assertTrue(texto.startswith("\ufeffFecha;Categoría;Proveedor"))
        self.assertIn("05/12/2026;Internet;Duppini;Fibra;20000,00;4200,00;24200,00;Débito automático;No;", texto)
        self.assertIn('"Suscripción; equipo"', texto)
        self.assertIn("TOTAL;;;;40000,00;4200,00;44200,00", texto)
        self.assertIn('filename="gastos-2026-12.csv"', respuesta.headers["content-disposition"])

    def test_resultado_estimado_del_mes(self):
        self.db.productos.insert_one({"codigo": "P1", "precio_costo": 600})
        self.db.pedidos.insert_one({"fecha": datetime(2026, 12, 10), "estado": "ENTREGADO", "total": 10000,
                                    "subtotal": 10000, "items": [{"codigo": "P1", "cantidad": 10, "subtotal": 10000}]})
        self.db.pedidos.insert_one({"fecha": datetime(2026, 12, 11), "estado": "CANCELADO", "total": 5000, "items": []})
        self.db.pedidos.insert_one({"fecha": datetime(2027, 1, 2), "estado": "ENTREGADO", "total": 7000, "items": []})
        self._crear(importe_total=1500, iva=260.33)
        r = g_routes.resultado_mes("2026-12", ADMIN)
        self.assertEqual(r["ventas"], 10000)
        self.assertEqual(r["costo_mercaderia"], 6000)
        self.assertEqual(r["gastos"], 1500)
        self.assertEqual(r["resultado_estimado"], 2500)
        self.assertEqual(r["iva_credito_fiscal_gastos"], 260.33)
        self.assertIn("Estimado", r["nota"])
        # Gestión también suma estos gastos.
        fila = next(m for m in gestion_routes.rentabilidad(2)["meses"] if m["mes"] == "2026-12")
        self.assertEqual(fila["gastos"], 1500)

    def test_comprobante_foto_y_pdf(self):
        main.app.dependency_overrides[verificar_admin] = lambda: ADMIN
        try:
            with patch("services.cloudinary_service.subir_comprobante", return_value="https://res.cloudinary.com/x/c") as subir:
                cliente = TestClient(main.app)
                pdf = cliente.post("/gastos-empresa/comprobante", files={"archivo": ("f.pdf", b"%PDF-1.4 hola", "application/pdf")})
                foto = cliente.post("/gastos-empresa/comprobante", files={"archivo": ("f.jpg", b"\xff\xd8\xff", "image/jpeg")})
                malo = cliente.post("/gastos-empresa/comprobante", files={"archivo": ("f.exe", b"MZ", "application/octet-stream")})
        finally:
            main.app.dependency_overrides.pop(verificar_admin, None)
        self.assertEqual(pdf.json()["tipo"], "pdf")
        self.assertEqual(foto.json()["tipo"], "imagen")
        self.assertEqual(malo.status_code, 400)
        self.assertEqual([c.args[1] for c in subir.call_args_list], [True, False])

    def test_solo_admin(self):
        r = TestClient(main.app).get("/gastos-empresa/")
        self.assertIn(r.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
