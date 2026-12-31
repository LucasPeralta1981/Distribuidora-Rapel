"""PDF de comprobantes: factura electrónica ARCA (con CAE y QR) y comprobante interno.

Los dos comparten el mismo diseño de hoja A4 completa:

* arriba, en cada página: logo de R.A.P.E.L + datos del emisor, recuadro de la
  letra con su código y datos del comprobante; debajo, el bloque del cliente;
* al medio, la tabla de renglones, cuyo recuadro se estira hasta el pie;
* abajo de todo (en la última página): totales, leyendas, QR y CAE. Si los
  renglones no entran, se pagina repitiendo encabezado, cliente y títulos de la
  tabla, y las páginas intermedias dicen "Continúa en la página siguiente".

El logo está dentro del backend (backend/assets/rapel-logo.png), así el PDF no
depende de internet.
"""

import os
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as canvas_mod
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Paragraph,
    Table,
    TableStyle,
)


AZUL = colors.HexColor("#28499a")
AZUL_CLARO = colors.HexColor("#eef2fa")
GRIS_LINEA = colors.HexColor("#c7cfdf")
GRIS_TEXTO = colors.HexColor("#4b5563")
ROJO = colors.HexColor("#b91c1c")

ANCHO_HOJA, ALTO_HOJA = A4
MARGEN = 28
ANCHO_UTIL = ANCHO_HOJA - 2 * MARGEN

ALTO_ENCABEZADO = 106
ALTO_CLIENTE = 52
ALTO_BANNER = 16
SEPARACION = 8

RUTA_LOGO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "rapel-logo.png")
_logo_cache = {}


def _logo():
    if "img" not in _logo_cache:
        try:
            _logo_cache["img"] = ImageReader(RUTA_LOGO)
        except Exception:
            _logo_cache["img"] = None
    return _logo_cache["img"]


# ==========================================
# ESTILOS Y AYUDAS
# ==========================================

def _estilo(nombre, **kw):
    base = dict(fontName="Helvetica", fontSize=8, leading=10, textColor=colors.black)
    base.update(kw)
    return ParagraphStyle(nombre, **base)


E_CHICO = _estilo("chico")
E_CHICO_GRIS = _estilo("chico_gris", textColor=GRIS_TEXTO)
E_CELDA = _estilo("celda", fontSize=8, leading=9.5)
E_CELDA_DER = _estilo("celda_der", fontSize=8, leading=9.5, alignment=TA_RIGHT)
E_CELDA_COD = _estilo("celda_cod", fontSize=7.2, leading=9.5)
E_CELDA_CEN = _estilo("celda_cen", fontSize=8, leading=9.5, alignment=TA_CENTER)
E_TITULO_COL = _estilo("titulo_col", fontName="Helvetica-Bold", fontSize=8, leading=9.5, textColor=colors.white)
E_TITULO_COL_DER = _estilo("titulo_col_der", parent=E_TITULO_COL, fontName="Helvetica-Bold", fontSize=8,
                           leading=9.5, textColor=colors.white, alignment=TA_RIGHT)
E_TITULO_COL_CEN = _estilo("titulo_col_cen", fontName="Helvetica-Bold", fontSize=8, leading=9.5,
                           textColor=colors.white, alignment=TA_CENTER)


def _t(valor, vacio="-"):
    texto = str(valor if valor is not None else "").strip()
    return escape(texto) if texto else vacio


def _campo(etiqueta, valor, estilo=E_CHICO):
    return Paragraph(f"<b>{escape(etiqueta)}</b> {_t(valor)}", estilo)


def _dibujar(c, flowable, x, y_arriba, ancho):
    """Dibuja un flowable con su borde superior en y_arriba; devuelve su alto."""
    _, alto = flowable.wrap(ancho, 10000)
    flowable.drawOn(c, x, y_arriba - alto)
    return alto


def _pesos(valor):
    numero = float(valor or 0)
    texto = f"{numero:,.2f}"
    return "$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _importe(valor):
    """Importe con formato argentino; si no es un número, se muestra tal cual."""
    try:
        return _pesos(float(valor))
    except (TypeError, ValueError):
        return f"$ {valor}"


def _cuit_con_guiones(valor):
    digitos = "".join(ch for ch in str(valor or "") if ch.isdigit())
    if len(digitos) == 11:
        return f"{digitos[:2]}-{digitos[2:10]}-{digitos[10]}"
    return str(valor or "")


def _qr_arca(url, tamano=95):
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing

    widget = QrCodeWidget(url or " ")
    widget.barLevel = "M"
    x1, y1, x2, y2 = widget.getBounds()
    ancho, alto = x2 - x1, y2 - y1
    dibujo = Drawing(tamano, tamano, transform=[tamano / ancho, 0, 0, tamano / alto, 0, 0])
    dibujo.add(widget)
    return dibujo


# ==========================================
# MOTOR COMÚN DE LA HOJA
# ==========================================

def _render_comprobante(*, banner, emisor_lineas, titulo_emisor, letra, codigo_letra, titulo_cbte,
                        datos_cbte, cliente, columnas, filas, alto_pie, dibujar_pie, titulo_pdf):
    """Arma el PDF.

    emisor_lineas / datos_cbte: listas de flowables (Paragraph) del encabezado.
    cliente: lista de filas [(etiqueta, valor), (etiqueta, valor)] del bloque cliente.
    columnas: [(titulo, ancho, alineacion 'L'|'R'|'C')], la suma debe ser ANCHO_UTIL.
    filas: listas de textos (ya formateados) por renglón.
    dibujar_pie(c, x, y_abajo, ancho, alto): dibuja totales/CAE en la última página.
    """
    buffer = BytesIO()
    y_tope = ALTO_HOJA - MARGEN - (ALTO_BANNER if banner else 0)
    y_cliente = y_tope - ALTO_ENCABEZADO - SEPARACION
    y_tabla_arriba = y_cliente - ALTO_CLIENTE - SEPARACION
    y_tabla_abajo = MARGEN + alto_pie + SEPARACION
    anchos = [col[1] for col in columnas]

    def encabezado(c, doc):
        c.saveState()
        c.setTitle(titulo_pdf)
        if banner:
            c.setFillColor(ROJO)
            c.setFont("Helvetica-Bold", 9.5)
            c.drawCentredString(ANCHO_HOJA / 2, y_tope + 4, banner)

        # Recuadro del encabezado
        c.setStrokeColor(AZUL)
        c.setLineWidth(1.2)
        c.roundRect(MARGEN, y_tope - ALTO_ENCABEZADO, ANCHO_UTIL, ALTO_ENCABEZADO, 4, stroke=1, fill=0)
        c.setFillColor(AZUL)
        c.rect(MARGEN + 1, y_tope - 4.5, ANCHO_UTIL - 2, 3.5, stroke=0, fill=1)

        ancho_caja = 54
        centro = MARGEN + ANCHO_UTIL / 2
        # Línea vertical central (debajo del recuadro de la letra)
        c.setLineWidth(0.6)
        c.setStrokeColor(GRIS_LINEA)
        c.line(centro, y_tope - ALTO_ENCABEZADO + 8, centro, y_tope - 62)

        # Columna izquierda: logo + emisor
        x_izq = MARGEN + 10
        ancho_izq = centro - ancho_caja / 2 - x_izq - 8
        y = y_tope - 9
        logo = _logo()
        alto_logo = 52
        if logo is not None:
            iw, ih = logo.getSize()
            ancho_logo = alto_logo * iw / ih
            c.drawImage(logo, x_izq, y - alto_logo, width=ancho_logo, height=alto_logo, mask="auto")
            x_txt = x_izq + ancho_logo + 8
            ancho_txt = ancho_izq - ancho_logo - 8
            if titulo_emisor:
                _dibujar(c, titulo_emisor, x_txt, y - 6, ancho_txt)
        else:
            if titulo_emisor:
                _dibujar(c, titulo_emisor, x_izq, y - 6, ancho_izq)
        y -= alto_logo + 6
        for linea in emisor_lineas:
            y -= _dibujar(c, linea, x_izq, y, ancho_izq) + 1.5

        # Recuadro de la letra (centrado sobre el borde superior)
        alto_caja = 54
        x_caja = centro - ancho_caja / 2
        y_caja = y_tope - alto_caja - 6
        c.setFillColor(colors.white)
        c.setStrokeColor(AZUL)
        c.setLineWidth(1.4)
        c.rect(x_caja, y_caja, ancho_caja, alto_caja, stroke=1, fill=1)
        c.setFillColor(AZUL)
        c.setFont("Helvetica-Bold", 30)
        c.drawCentredString(centro, y_caja + 20, letra or "")
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 6.5 if len(codigo_letra) == 1 else 5.3)
        for i, renglon in enumerate(codigo_letra):
            c.drawCentredString(centro, y_caja + (10 if len(codigo_letra) == 1 else 11) - i * 6.5, renglon)

        # Columna derecha: datos del comprobante
        x_der = centro + ancho_caja / 2 + 12
        ancho_der = MARGEN + ANCHO_UTIL - 10 - x_der
        y = y_tope - 12
        y -= _dibujar(c, titulo_cbte, x_der, y, ancho_der) + 4
        for linea in datos_cbte:
            y -= _dibujar(c, linea, x_der, y, ancho_der) + 1.5

        # Bloque del cliente
        c.setStrokeColor(GRIS_LINEA)
        c.setFillColor(AZUL_CLARO)
        c.setLineWidth(0.8)
        c.roundRect(MARGEN, y_cliente - ALTO_CLIENTE, ANCHO_UTIL, ALTO_CLIENTE, 4, stroke=1, fill=1)
        mitad = (ANCHO_UTIL - 20) / 2
        y = y_cliente - 7
        for izq, der in cliente:
            alto_i = _dibujar(c, _campo(izq[0], izq[1]), MARGEN + 10, y, mitad - 6)
            alto_d = _dibujar(c, _campo(der[0], der[1]), MARGEN + 10 + mitad + 6, y, mitad - 6) if der else 0
            y -= max(alto_i, alto_d) + 3
        c.restoreState()

    def recuadro_tabla(c, doc):
        # El recuadro y las divisiones de columna van de la tabla hasta el pie.
        c.saveState()
        c.setStrokeColor(GRIS_LINEA)
        c.setLineWidth(0.6)
        x = MARGEN
        for ancho in anchos[:-1]:
            x += ancho
            c.line(x, y_tabla_arriba, x, y_tabla_abajo)
        c.setStrokeColor(AZUL)
        c.setLineWidth(1)
        c.rect(MARGEN, y_tabla_abajo, ANCHO_UTIL, y_tabla_arriba - y_tabla_abajo, stroke=1, fill=0)
        c.restoreState()

    def pie(c, pagina, total):
        c.saveState()
        if pagina == total:
            dibujar_pie(c, MARGEN, MARGEN, ANCHO_UTIL, alto_pie)
        else:
            c.setFillColor(GRIS_TEXTO)
            c.setFont("Helvetica-Oblique", 9)
            c.drawRightString(MARGEN + ANCHO_UTIL, y_tabla_abajo - 16, "Continúa en la página siguiente »")
        c.setFillColor(GRIS_TEXTO)
        c.setFont("Helvetica", 7)
        c.drawRightString(MARGEN + ANCHO_UTIL, MARGEN - 14, f"Página {pagina} de {total}")
        c.restoreState()

    class CanvasNumerado(canvas_mod.Canvas):
        """Guarda las páginas y dibuja el pie al final, cuando ya se sabe el total."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._paginas = []

        def showPage(self):
            self._paginas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._paginas)
            for numero, estado in enumerate(self._paginas, start=1):
                self.__dict__.update(estado)
                pie(self, numero, total)
                super().showPage()
            super().save()

    marco = Frame(MARGEN, y_tabla_abajo, ANCHO_UTIL, y_tabla_arriba - y_tabla_abajo,
                  leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="renglones")
    documento = BaseDocTemplate(buffer, pagesize=A4, leftMargin=MARGEN, rightMargin=MARGEN,
                                topMargin=MARGEN, bottomMargin=MARGEN, title=titulo_pdf, author="R.A.P.E.L")
    documento.addPageTemplates([PageTemplate(id="hoja", frames=[marco], onPage=encabezado,
                                             onPageEnd=recuadro_tabla)])

    estilos_titulo = {"L": E_TITULO_COL, "R": E_TITULO_COL_DER, "C": E_TITULO_COL_CEN, "K": E_TITULO_COL}
    estilos_celda = {"L": E_CELDA, "R": E_CELDA_DER, "C": E_CELDA_CEN, "K": E_CELDA_COD}
    datos = [[Paragraph(escape(col[0]), estilos_titulo[col[2]]) for col in columnas]]
    for fila in filas:
        datos.append([Paragraph(escape(str(valor if valor is not None else "")), estilos_celda[col[2]])
                      for valor, col in zip(fila, columnas)])
    if not filas:
        datos.append([Paragraph("", E_CELDA) for _ in columnas])

    tabla = Table(datos, colWidths=anchos, repeatRows=1, hAlign="LEFT")
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#e3e7ef")),
    ]))
    documento.build([tabla], canvasmaker=CanvasNumerado)
    pdf = buffer.getvalue()
    buffer.close()
    return pdf


def _caja_totales(c, x_der, y_arriba, ancho, renglones):
    """Recuadro de totales alineado a la derecha; el último renglón es el TOTAL. Devuelve el alto."""
    e_et = _estilo("tot_et", fontSize=8.5, leading=11, alignment=TA_RIGHT, textColor=GRIS_TEXTO)
    e_val = _estilo("tot_val", fontSize=8.5, leading=11, alignment=TA_RIGHT)
    e_et_t = _estilo("tot_et_t", fontName="Helvetica-Bold", fontSize=11, leading=14, alignment=TA_RIGHT,
                     textColor=colors.white)
    e_val_t = _estilo("tot_val_t", fontName="Helvetica-Bold", fontSize=12, leading=14, alignment=TA_RIGHT,
                      textColor=colors.white)
    datos = []
    for i, (etiqueta, valor) in enumerate(renglones):
        ultimo = i == len(renglones) - 1
        datos.append([Paragraph(escape(etiqueta), e_et_t if ultimo else e_et),
                      Paragraph(escape(valor), e_val_t if ultimo else e_val)])
    tabla = Table(datos, colWidths=[ancho - 110, 110])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -2), AZUL_CLARO),
        ("BACKGROUND", (0, -1), (-1, -1), AZUL),
        ("BOX", (0, 0), (-1, -1), 0.8, AZUL),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("TOPPADDING", (0, -1), (-1, -1), 5),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 5),
    ]))
    _, alto = tabla.wrap(ancho, 1000)
    tabla.drawOn(c, x_der - ancho, y_arriba - alto)
    return alto


# ==========================================
# COMPROBANTE INTERNO (SIN CAE)
# ==========================================

def generar_factura_pdf(
    factura,
    pedido
):
    """Comprobante interno del pedido (no válido como factura)."""
    titulo_emisor = Paragraph(
        "<font size=13 color='#28499a'><b>R.A.P.E.L</b></font>",
        _estilo("emisor_tit", leading=15),
    )
    emisor_lineas = [Paragraph("Repuestos, accesorios y herramientas · Tandil, Buenos Aires", E_CHICO_GRIS)]
    titulo_cbte = Paragraph(
        f"<font size=14 color='#28499a'><b>COMPROBANTE N° {_t(factura.get('numero'))}</b></font>",
        _estilo("cbte_tit", leading=17),
    )
    datos_cbte = [
        Paragraph("<font color='#b91c1c'><b>COMPROBANTE NO VÁLIDO COMO FACTURA</b></font>", E_CHICO),
        _campo("Fecha:", factura.get("fecha")),
        _campo("Pedido:", factura.get("pedido_id")),
        _campo("Estado de pago:", pedido.get("estado_pago")),
    ]
    cliente = [
        (("Cliente:", pedido.get("cliente_email")), ("Entrega:", pedido.get("tipo_entrega", "RETIRO"))),
        (("Dirección de envío:", pedido.get("direccion_envio")), None),
    ]
    columnas = [("Código", 86, "K"), ("Producto", 263, "L"), ("Cant.", 40, "R"),
                ("Precio", 75, "R"), ("Subtotal", ANCHO_UTIL - 464, "R")]
    filas = [[item.get("codigo", ""), item.get("nombre", ""), item.get("cantidad", ""),
              _importe(item.get("precio", "")), _importe(item.get("subtotal", ""))]
             for item in pedido.get("items", [])]

    etiqueta_iva, iva_pedido = "IVA:", pedido.get("iva", 0)
    if pedido.get("iva_incluido"):
        etiqueta_iva = "IVA incluido (21%):"
        try:
            # IVA contenido según la alícuota de cada producto (21 %, 10,5 %, ...).
            from services.factura_electronica_service import importes_pedido
            from services.arca_service import _texto_alicuota
            contenido = importes_pedido(pedido, "B")
            iva_pedido = float(contenido["iva"])
            textos = " y ".join(f"{_texto_alicuota(a['alicuota'])}%" for a in contenido["alicuotas"])
            etiqueta_iva = f"IVA incluido ({textos}):"
        except Exception:
            pass

    def dibujar_pie(c, x, y, ancho, alto):
        renglones = [("Subtotal:", _importe(pedido.get("subtotal", 0))),
                     ("Descuento:", _importe(pedido.get("descuento", 0))),
                     (etiqueta_iva, _importe(iva_pedido))]
        if float(pedido.get("costo_envio", 0) or 0) > 0:
            renglones.append(("Envío:", _importe(pedido["costo_envio"])))
        renglones.append(("TOTAL:", _importe(pedido.get("total", 0))))
        _caja_totales(c, x + ancho, y + alto, 250, renglones)
        _dibujar(c, Paragraph("<i>Gracias por comprar en R.A.P.E.L</i>",
                              _estilo("gracias", fontSize=10, leading=12, textColor=AZUL)),
                 x, y + alto - 4, ancho - 270)
        _dibujar(c, Paragraph("Este comprobante es un resumen interno del pedido y no reemplaza a la "
                              "factura electrónica.", E_CHICO_GRIS), x, y + alto - 22, ancho - 270)

    return _render_comprobante(
        banner=None, emisor_lineas=emisor_lineas, titulo_emisor=titulo_emisor, letra="X",
        codigo_letra=["NO VÁLIDO", "COMO FACTURA"],
        titulo_cbte=titulo_cbte, datos_cbte=datos_cbte, cliente=cliente, columnas=columnas, filas=filas,
        alto_pie=115, dibujar_pie=dibujar_pie, titulo_pdf=f"Comprobante {factura.get('numero', '')}",
    )


# ==========================================
# FACTURA ELECTRÓNICA ARCA (CON CAE Y QR)
# ==========================================

def generar_factura_electronica_pdf(factura, pedido):
    """PDF de la factura electrónica con CAE y el QR de ARCA (RG 4892)."""
    from services.arca_service import fecha_legible

    emisor = factura.get("emisor", {}) or {}
    receptor = factura.get("receptor", {}) or {}
    importes = factura.get("importes_fiscales", {}) or {}
    letra = factura.get("letra", "")
    es_a = letra == "A"

    banner = (None if factura.get("ambiente") == "PRODUCCION"
              else "HOMOLOGACIÓN — COMPROBANTE DE PRUEBA SIN VALIDEZ FISCAL")

    fantasia = str(emisor.get("nombre_fantasia") or "").strip()
    titulo_emisor = Paragraph(
        f"<font size=11 color='#28499a'><b>{_t(emisor.get('razon_social') or 'RAPEL')}</b></font>"
        + (f"<br/><font size=7.5 color='#4b5563'>Nombre de fantasía: {escape(fantasia)}</font>" if fantasia else ""),
        _estilo("emisor_tit", leading=13),
    )
    emisor_lineas = [
        _campo("Domicilio comercial:", emisor.get("domicilio")),
        _campo("Condición frente al IVA:", emisor.get("condicion_iva_texto")),
    ]
    titulo_cbte = Paragraph(
        "<font size=17 color='#28499a'><b>FACTURA</b></font>"
        "&nbsp;&nbsp;<font size=8 color='#4b5563'>ORIGINAL</font>",
        _estilo("cbte_tit", leading=19),
    )
    numero_fiscal = str(factura.get("numero_fiscal") or "")
    pto, _, nro = numero_fiscal.partition("-")
    datos_cbte = [
        Paragraph(f"<b>Punto de venta:</b> {_t(pto)}&nbsp;&nbsp;&nbsp;<b>Comp. N°:</b> {_t(nro)}",
                  _estilo("nro", fontSize=9, leading=11)),
        _campo("Fecha de emisión:", fecha_legible(factura.get("fecha_comprobante", ""))),
        _campo("CUIT:", _cuit_con_guiones(emisor.get("cuit"))),
        _campo("Ingresos Brutos:", emisor.get("iibb")),
        _campo("Fecha de inicio de actividades:", emisor.get("inicio_actividades")),
    ]

    doc_tipo = int(receptor.get("doc_tipo") or 99)
    if doc_tipo == 99:
        documento_receptor = ("Documento:", "Sin identificar")
    else:
        nro_doc = _cuit_con_guiones(receptor.get("doc_nro")) if doc_tipo in (80, 86) else receptor.get("doc_nro")
        documento_receptor = (f"{receptor.get('doc_tipo_texto') or 'Documento'}:", nro_doc)
    cliente = [
        (("Apellido y nombre / Razón social:", receptor.get("nombre") or pedido.get("cliente_email")),
         documento_receptor),
        (("Condición frente al IVA:", receptor.get("condicion_iva_texto")), ("Domicilio:", receptor.get("domicilio"))),
        (("Condición de venta:", "Contado"), ("Pedido:", factura.get("pedido_id"))),
    ]

    # Detalle (en factura A los precios van sin IVA, cada renglón según su alícuota)
    from services.arca_service import _texto_alicuota

    alicuotas = list(importes.get("alicuotas") or [])
    if es_a and not alicuotas:
        # Facturas emitidas antes de discriminar por alícuota: todo al 21 %.
        alicuotas = [{"alicuota": 21, "base": importes.get("neto"), "iva": importes.get("iva")}]
    fiscal_por_renglon = {r.get("indice"): r for r in (importes.get("renglones") or []) if isinstance(r, dict)}
    fiscal_envio = importes.get("envio") or {}
    alic_envio = fiscal_envio.get("alicuota", 21)

    def _neto_renglon(bruto, alicuota, fiscal):
        # Sin descuento en el renglón: el neto fiscal exacto (así los renglones suman el neto gravado).
        if fiscal and abs(float(fiscal.get("total") or 0) - float(bruto or 0)) < 0.005:
            return float(fiscal.get("neto") or 0)
        return _neto(bruto, alicuota)

    def _neto(valor, alicuota):
        tasa = 1 + float(alicuota or 0) / 100
        return round(float(valor or 0) / tasa + 1e-9, 2)

    if es_a:
        columnas = [("Código", 86, "K"), ("Producto / Servicio", 0, "L"), ("Cant.", 34, "R"),
                    ("Precio unit. s/IVA", 82, "R"), ("Alíc. IVA", 44, "C"), ("Subtotal s/IVA", 82, "R")]
    else:
        columnas = [("Código", 86, "K"), ("Producto / Servicio", 0, "L"), ("Cant.", 34, "R"),
                    ("Precio unit.", 82, "R"), ("Subtotal", 82, "R")]
    flexible = ANCHO_UTIL - sum(col[1] for col in columnas)
    columnas = [(t, a or flexible, al) for t, a, al in columnas]

    filas = []
    suma_renglones = 0.0
    for indice, item in enumerate(pedido.get("items", [])):
        precio = float(item.get("precio", item.get("precio_unitario", 0)) or 0)
        subtotal = float(item.get("subtotal", 0) or 0)
        if es_a:
            fiscal = fiscal_por_renglon.get(indice) or {}
            alicuota = fiscal.get("alicuota", 21)
            precio, subtotal = _neto(precio, alicuota), _neto_renglon(subtotal, alicuota, fiscal)
            suma_renglones += subtotal
        fila = [item.get("codigo", ""), item.get("nombre", ""), item.get("cantidad", ""), _pesos(precio)]
        if es_a:
            fila.append(f"{_texto_alicuota(alicuota)}%")
        fila.append(_pesos(subtotal))
        filas.append(fila)
    envio = float(pedido.get("costo_envio", 0) or 0)
    if envio > 0:
        if es_a:
            envio = _neto_renglon(envio, alic_envio, fiscal_envio)
            suma_renglones += envio
        fila = (["", "Envío", "1", _pesos(envio)] + ([f"{_texto_alicuota(alic_envio)}%"] if es_a else [])
                + [_pesos(envio)])
        filas.append(fila)

    totales = []
    if es_a:
        # Descuentos (cupón, especiales) y ajustes, sin IVA: lo que separa los renglones del neto.
        diferencia = round(suma_renglones - float(importes.get("neto") or 0), 2)
        if diferencia > 0.004:
            totales.append(("Descuento s/IVA:", "- " + _pesos(diferencia)))
        elif diferencia < -0.004:
            totales.append(("Ajuste s/IVA:", "+ " + _pesos(-diferencia)))
        totales.append(("Importe neto gravado:", _pesos(importes.get("neto"))))
        for alic in alicuotas:
            totales.append((f"IVA {_texto_alicuota(alic.get('alicuota', 21))}%:", _pesos(alic.get("iva"))))
        totales.append(("Importe otros tributos:", _pesos(0)))
    else:
        descuento = float(pedido.get("descuento", 0) or 0)
        if descuento > 0:
            totales.append(("Descuento:", "- " + _pesos(descuento)))
    totales.append(("IMPORTE TOTAL:", _pesos(importes.get("total"))))
    texto_alicuotas = " y ".join(f"{_texto_alicuota(a.get('alicuota', 21))}%" for a in alicuotas)

    def dibujar_pie(c, x, y, ancho, alto):
        arriba = y + alto
        ancho_tot = 250
        alto_tot = _caja_totales(c, x + ancho, arriba, ancho_tot, totales)

        # Izquierda de los totales: leyenda Ley 27.743 (factura B) u observaciones
        ancho_izq = ancho - ancho_tot - 14
        if letra == "B":
            leyenda = Table([
                [Paragraph("<b>Régimen de Transparencia Fiscal al Consumidor (Ley 27.743)</b>",
                           _estilo("ley", fontSize=7.5, leading=9.5, textColor=AZUL))],
                [Paragraph(f"<b>IVA contenido:</b> {escape(_pesos(importes.get('iva')))}", E_CHICO)],
                [Paragraph(f"<b>Otros impuestos nacionales indirectos:</b> {escape(_pesos(0))}", E_CHICO)],
            ], colWidths=[ancho_izq])
            leyenda.setStyle(TableStyle([
                ("BOX", (0, 0), (-1, -1), 0.6, GRIS_LINEA),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ]))
            _dibujar(c, leyenda, x, arriba, ancho_izq)
        elif es_a:
            plural = "s" if len(alicuotas) > 1 else ""
            _dibujar(c, Paragraph("Precios unitarios y subtotales expresados sin IVA. "
                                  f"Alícuota{plural} de IVA aplicada{plural}: {texto_alicuotas}.",
                                  E_CHICO_GRIS), x, arriba, ancho_izq)

        # Franja inferior: QR + autorización + CAE
        alto_franja = 92
        y_franja = y
        c.setStrokeColor(AZUL)
        c.setLineWidth(1.2)
        c.line(x, y_franja + alto_franja + 4, x + ancho, y_franja + alto_franja + 4)
        qr = _qr_arca(factura.get("qr_url", ""), tamano=86)
        qr.drawOn(c, x, y_franja + 2)

        x_txt = x + 98
        _dibujar(c, Paragraph("<font size=11 color='#28499a'><b>Comprobante autorizado por ARCA</b></font>",
                              _estilo("aut", leading=14)), x_txt, y_franja + alto_franja - 4, 230)
        _dibujar(c, Paragraph("Esta factura electrónica puede verificarse escaneando el código QR "
                              "o en www.afip.gob.ar/fe/qr", E_CHICO_GRIS), x_txt, y_franja + alto_franja - 24, 220)

        caja_cae = Table([
            [Paragraph("CAE N°:", _estilo("cae_et", fontSize=8.5, leading=11, alignment=TA_RIGHT,
                                          textColor=GRIS_TEXTO)),
             Paragraph(f"<b>{_t(factura.get('cae'))}</b>", _estilo("cae_v", fontSize=11, leading=13))],
            [Paragraph("Fecha de vto. de CAE:", _estilo("vto_et", fontSize=8.5, leading=11, alignment=TA_RIGHT,
                                                        textColor=GRIS_TEXTO)),
             Paragraph(f"<b>{_t(fecha_legible(factura.get('cae_vencimiento', '')))}</b>",
                       _estilo("vto_v", fontSize=11, leading=13))],
        ], colWidths=[105, 105])
        caja_cae.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.8, AZUL),
            ("BACKGROUND", (0, 0), (-1, -1), AZUL_CLARO),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        _, alto_cae = caja_cae.wrap(210, 200)
        caja_cae.drawOn(c, x + ancho - 210, y_franja + (alto_franja - alto_cae) / 2)

    alto_pie = (186 + 16 * max(len(totales) - 5, 0)) if es_a else 166
    codigo = f"COD. {int(factura.get('cbte_tipo', 0) or 0):03d}"
    return _render_comprobante(
        banner=banner, emisor_lineas=emisor_lineas, titulo_emisor=titulo_emisor, letra=letra,
        codigo_letra=[codigo], titulo_cbte=titulo_cbte, datos_cbte=datos_cbte, cliente=cliente,
        columnas=columnas, filas=filas, alto_pie=alto_pie, dibujar_pie=dibujar_pie,
        titulo_pdf=f"Factura {letra} {numero_fiscal}",
    )
