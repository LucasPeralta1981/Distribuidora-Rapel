"""Factura electrónica ARCA con IVA discriminado por alícuota (21 %, 10,5 %, ...).

Usa el web service simulado y la base en memoria de test_factura_arca.
"""

import os
import re
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from tests.test_factura_arca import (  # noqa: E402
    ADMIN, CUIT_CLIENTE, BaseArca, WSFalso, entorno, resp_cae, resp_ultimo,
)
from services import arca_service, factura_electronica_service, pdf_service  # noqa: E402

RECEPTOR_A = {"condicion_iva_receptor": "RESPONSABLE_INSCRIPTO", "doc_tipo": "CUIT",
              "doc_nro": CUIT_CLIENTE, "nombre": "Taller SA"}
D = Decimal


def _item(codigo, subtotal, cantidad=1, **extra):
    precio = round(subtotal / cantidad, 2)
    return {"codigo": codigo, "nombre": f"Producto {codigo}", "precio": precio, "precio_unitario": precio,
            "cantidad": cantidad, "subtotal": subtotal, **extra}


def _cuadra(test, imp):
    """neto + iva == total; por alícuota base + iva == total y la suma de alícuotas da los totales."""
    test.assertEqual(imp["neto"] + imp["iva"], imp["total"])
    test.assertEqual(sum(a["base"] for a in imp["alicuotas"]), imp["neto"])
    test.assertEqual(sum(a["iva"] for a in imp["alicuotas"]), imp["iva"])
    test.assertEqual(sum(a["total"] for a in imp["alicuotas"]), imp["total"])
    for a in imp["alicuotas"]:
        test.assertEqual(a["base"] + a["iva"], a["total"])
        # Importe de cada AlicIva = BaseImp x alícuota (tolerancia de 1 centavo).
        esperado = (a["base"] * D(str(a["alicuota"])) / 100).quantize(D("0.01"))
        test.assertLessEqual(abs(a["iva"] - esperado), D("0.01"))
        # Los renglones de cada alícuota suman su base.
        renglones = [r for r in imp["renglones"] if r["alicuota"] == a["alicuota"]]
        if imp.get("envio") and imp["envio"]["alicuota"] == a["alicuota"]:
            renglones.append(imp["envio"])
        if renglones:
            test.assertEqual(sum(r["neto"] for r in renglones), a["base"])
            test.assertEqual(sum(r["total"] for r in renglones), a["total"])


class CalculoPorAlicuota(unittest.TestCase):
    def test_mixto_21_y_10_5(self):
        imp = arca_service.calcular_importes(
            2315, "A", [{"importe": 1210, "alicuota": 21}, {"importe": 1105, "alicuota": 10.5}])
        _cuadra(self, imp)
        por = {a["alicuota"]: a for a in imp["alicuotas"]}
        self.assertEqual((por[21.0]["id"], por[21.0]["base"], por[21.0]["iva"]), (5, D("1000.00"), D("210.00")))
        self.assertEqual((por[10.5]["id"], por[10.5]["base"], por[10.5]["iva"]), (4, D("1000.00"), D("105.00")))
        self.assertEqual((imp["neto"], imp["iva"], imp["total"]), (D("2000.00"), D("315.00"), D("2315.00")))
        self.assertIsNone(imp["alicuota"])  # mixta

    def test_solo_10_5(self):
        imp = arca_service.calcular_importes(
            9876.54, "B", [{"importe": 1234.56, "alicuota": "10.5"}, {"importe": 8641.98, "alicuota": 10.5}])
        _cuadra(self, imp)
        self.assertEqual([a["id"] for a in imp["alicuotas"]], [4])
        self.assertEqual(imp["alicuota"], 10.5)

    def test_con_envio_al_21(self):
        imp = arca_service.calcular_importes(
            6105.50, "A", [{"importe": 5525, "alicuota": 10.5}], envio=580.50)
        _cuadra(self, imp)
        por = {a["alicuota"]: a for a in imp["alicuotas"]}
        self.assertEqual(por[21.0]["total"], D("580.50"))   # sólo el envío
        self.assertEqual(por[10.5]["total"], D("5525.00"))
        self.assertEqual(imp["envio"]["alicuota"], 21.0)

    def test_con_cupon_prorrateado(self):
        # 10 % de cupón sobre 1210 (21 %) + 1105 (10,5 %): total 2083,50.
        imp = arca_service.calcular_importes(
            2083.50, "A", [{"importe": 1210, "alicuota": 21}, {"importe": 1105, "alicuota": 10.5}])
        _cuadra(self, imp)
        por = {a["alicuota"]: a for a in imp["alicuotas"]}
        self.assertEqual(por[21.0]["total"], D("1089.00"))
        self.assertEqual(por[10.5]["total"], D("994.50"))

    def test_otras_alicuotas_y_errores(self):
        imp = arca_service.calcular_importes(
            1000, "B", [{"importe": 127, "alicuota": 27}, {"importe": 105, "alicuota": 5},
                        {"importe": 102.5, "alicuota": "2,5"}, {"importe": 100, "alicuota": 0},
                        {"importe": 565.5, "alicuota": None}])
        _cuadra(self, imp)
        self.assertEqual([a["id"] for a in imp["alicuotas"]], [6, 5, 8, 9, 3])
        cero = imp["alicuotas"][-1]
        self.assertEqual((cero["base"], cero["iva"]), (D("100.00"), D("0.00")))
        with self.assertRaises(arca_service.ArcaDatosInvalidos):
            arca_service.calcular_importes(100, "A", [{"importe": 100, "alicuota": 19, "codigo": "X1"}])
        # Sin renglones: como antes, todo al 21 %.
        imp = arca_service.calcular_importes(1210, "A")
        self.assertEqual((imp["neto"], imp["iva"], imp["alicuotas"][0]["id"]), (D("1000.00"), D("210.00"), 5))
        # Factura C: sin cambios, no discrimina aunque haya renglones al 10,5 %.
        imp = arca_service.calcular_importes(1105, "C", [{"importe": 1105, "alicuota": 10.5}])
        self.assertEqual((imp["neto"], imp["iva"], imp["alicuotas"]), (D("1105.00"), D("0.00"), []))

    def test_suma_exacta_en_muchos_totales(self):
        for centavos in range(1, 400001, 997):
            total = D(centavos) / 100
            a = (total * D("0.37")).quantize(D("0.01"))
            imp = arca_service.calcular_importes(
                total + D("123.45"), "A",
                [{"importe": a, "alicuota": 21}, {"importe": total - a, "alicuota": 10.5}], envio=D("123.45"))
            _cuadra(self, imp)
            self.assertEqual(imp["total"], (total + D("123.45")).quantize(D("0.01")))

    def test_detalle_wsfe_con_dos_alicuotas(self):
        imp = arca_service.calcular_importes(
            2315, "A", [{"importe": 1210, "alicuota": 21}, {"importe": 1105, "alicuota": 10.5}])
        detalle = arca_service.armar_detalle(1, "20261230", 80, CUIT_CLIENTE, imp, "A", "RESPONSABLE_INSCRIPTO")
        self.assertIn("<ar:ImpTotal>2315.00</ar:ImpTotal>", detalle)
        self.assertIn("<ar:ImpNeto>2000.00</ar:ImpNeto>", detalle)
        self.assertIn("<ar:ImpIVA>315.00</ar:ImpIVA>", detalle)
        self.assertIn(
            "<ar:Iva><ar:AlicIva><ar:Id>5</ar:Id><ar:BaseImp>1000.00</ar:BaseImp><ar:Importe>210.00</ar:Importe>"
            "</ar:AlicIva><ar:AlicIva><ar:Id>4</ar:Id><ar:BaseImp>1000.00</ar:BaseImp>"
            "<ar:Importe>105.00</ar:Importe></ar:AlicIva></ar:Iva>", detalle)


class EmisionConAlicuotas(BaseArca):
    def _pedido(self, items, total, **extra):
        from bson import ObjectId
        subtotal = sum(i["subtotal"] for i in items)
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)}, {"$set": {
            "items": items, "subtotal": subtotal, "total": total, **extra}})

    def _totales_pdf(self, factura):
        capturados = []
        original = pdf_service._caja_totales

        def espia(c, x, y, ancho, renglones):
            capturados.append(list(renglones))
            return original(c, x, y, ancho, renglones)

        filas = []
        render = pdf_service._render_comprobante

        def espia_render(**datos):
            filas.extend(datos["filas"])
            return render(**datos)

        with patch.object(pdf_service, "_caja_totales", espia), \
                patch.object(pdf_service, "_render_comprobante", espia_render):
            pdf = pdf_service.generar_factura_electronica_pdf(factura, self.pedido())
        self.assertTrue(pdf.startswith(b"%PDF"))
        return capturados[0], filas

    def test_factura_a_mixta_desde_producto_y_renglon(self):
        # Alícuota guardada en el renglón (10,5) y otra tomada del producto por código.
        self.db.productos.insert_one({"codigo": "IMP-10", "iva": 10.5})
        self.db.productos.insert_one({"codigo": "IMP-21", "iva": 21})
        self._pedido([_item("IMP-21", 1210, 2), _item("GUARDADO", 1105, iva=10.5),
                      _item("IMP-10", 552.50, iva=None)], 2867.50)
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(7)], FECAESolicitar=[resp_cae(8)])
        factura = self.emitir(ws, RECEPTOR_A)["factura"]
        sobre = ws.sobre("FECAESolicitar")
        self.assertIn("<ar:ImpTotal>2867.50</ar:ImpTotal>", sobre)
        self.assertIn("<ar:ImpNeto>2500.00</ar:ImpNeto>", sobre)
        self.assertIn("<ar:ImpIVA>367.50</ar:ImpIVA>", sobre)
        self.assertIn("<ar:Id>5</ar:Id><ar:BaseImp>1000.00</ar:BaseImp><ar:Importe>210.00</ar:Importe>", sobre)
        self.assertIn("<ar:Id>4</ar:Id><ar:BaseImp>1500.00</ar:BaseImp><ar:Importe>157.50</ar:Importe>", sobre)
        fiscales = factura["importes_fiscales"]
        self.assertEqual([r["alicuota"] for r in fiscales["renglones"]], [21.0, 10.5, 10.5])

        totales, filas = self._totales_pdf(factura)
        etiquetas = dict(totales)
        self.assertEqual(etiquetas["Importe neto gravado:"], "$ 2.500,00")
        self.assertEqual(etiquetas["IVA 21%:"], "$ 210,00")
        self.assertEqual(etiquetas["IVA 10,5%:"], "$ 157,50")
        self.assertNotIn("Descuento s/IVA:", etiquetas)
        self.assertEqual([f[4] for f in filas], ["21%", "10,5%", "10,5%"])
        self.assertEqual([f[3] for f in filas], ["$ 500,00", "$ 1.000,00", "$ 500,00"])  # unitario neto

    def test_factura_b_con_envio_y_cupon(self):
        # 1210 (21 %) + 1105 (10,5 %) - cupón 10 % (231,50) + envío 500 = 2583,50.
        self._pedido([_item("A21", 1210, iva=21), _item("B105", 1105, iva=10.5)], 2583.50,
                     descuento=231.50, cupon="RAPEL10", costo_envio=500, tipo_entrega="ENVIO")
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(0)], FECAESolicitar=[resp_cae(1)])
        factura = self.emitir(ws)["factura"]
        fiscales = factura["importes_fiscales"]
        por = {a["alicuota"]: a for a in fiscales["alicuotas"]}
        self.assertEqual(por[21.0]["total"], 1089 + 500)   # producto al 21 % con cupón + envío
        self.assertEqual(por[10.5]["total"], 994.50)
        self.assertEqual(round(fiscales["neto"] + fiscales["iva"], 2), 2583.50)
        sobre = ws.sobre("FECAESolicitar")
        self.assertEqual(sobre.count("<ar:AlicIva>"), 2)
        self.assertIn("<ar:ImpTotal>2583.50</ar:ImpTotal>", sobre)
        totales, _ = self._totales_pdf(factura)
        self.assertEqual(dict(totales)["Descuento:"], "- $ 231,50")

        # La misma venta como factura A: el descuento aparece sin IVA y todo suma.
        factura_a = dict(factura, letra="A", cbte_tipo=1)
        totales, filas = self._totales_pdf(factura_a)
        etiquetas = dict(totales)
        def valor(texto):
            return float(re.sub(r"[^\d,]", "", texto).replace(",", "."))
        suma_filas = sum(valor(f[5]) for f in filas)
        self.assertAlmostEqual(suma_filas - valor(etiquetas["Descuento s/IVA:"]),
                               valor(etiquetas["Importe neto gravado:"]), places=2)
        self.assertAlmostEqual(valor(etiquetas["Importe neto gravado:"]) + valor(etiquetas["IVA 21%:"])
                               + valor(etiquetas["IVA 10,5%:"]), 2583.50, places=2)
        self.assertEqual(filas[-1][1], "Envío")
        self.assertEqual(filas[-1][4], "21%")

    def test_previa_muestra_alicuotas_y_factura_vieja_sigue(self):
        self._pedido([_item("B105", 1105, iva=10.5)], 1105)
        with patch.dict(os.environ, entorno()):
            previa = factura_electronica_service.previa(self.pedido_id)
        self.assertEqual(previa["importes"]["alicuotas"][0]["id"], 4)
        self.assertEqual((previa["importes"]["neto"], previa["importes"]["iva"]), (1000.0, 105.0))
        # Factura A emitida antes del cambio (sin alícuotas guardadas): PDF al 21 % como antes.
        vieja = {"letra": "A", "cbte_tipo": 1, "numero_fiscal": "00003-00000001", "cae": "1",
                 "cae_vencimiento": "20270108", "fecha_comprobante": "20261229", "ambiente": "PRODUCCION",
                 "pedido_id": self.pedido_id, "qr_url": "https://www.afip.gob.ar/fe/qr/?p=e30=",
                 "emisor": {}, "receptor": {"doc_tipo": 80, "doc_nro": CUIT_CLIENTE},
                 "importes_fiscales": {"total": 1105, "neto": 913.22, "iva": 191.78}}
        totales, filas = self._totales_pdf(vieja)
        self.assertEqual(dict(totales)["IVA 21%:"], "$ 191,78")
        self.assertEqual(filas[0][4], "21%")

    def test_comprobante_interno_muestra_iva_por_alicuota(self):
        from services import factura_service
        import routes.facturas as facturas_routes
        self._pedido([_item("A21", 1210, iva=21), _item("B105", 1105, iva=10.5)], 2315,
                     iva=401.86, iva_incluido=True)
        factura_service.crear_factura(self.pedido_id)
        capturados = []
        original = pdf_service._caja_totales

        def espia(c, x, y, ancho, renglones):
            capturados.append(list(renglones))
            return original(c, x, y, ancho, renglones)

        with patch.object(pdf_service, "_caja_totales", espia):
            respuesta = facturas_routes.descargar_pdf(self.pedido_id, ADMIN)
        self.assertTrue(respuesta.body.startswith(b"%PDF"))
        etiquetas = dict(capturados[0])
        self.assertEqual(etiquetas["IVA incluido (21% y 10,5%):"], "$ 315,00")
        self.assertEqual(etiquetas["TOTAL:"], "$ 2.315,00")


if __name__ == "__main__":
    unittest.main()
