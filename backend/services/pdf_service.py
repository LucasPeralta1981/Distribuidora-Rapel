from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4

from reportlab.platypus import (
    SimpleDocTemplate,
    Table,
    TableStyle,
    Paragraph,
    Spacer
)

from reportlab.lib.styles import (
    getSampleStyleSheet
)


# ==========================================
# GENERAR FACTURA PDF
# ==========================================

def generar_factura_pdf(
    factura,
    pedido
):

    buffer = BytesIO()

    documento = SimpleDocTemplate(
        buffer,
        pagesize=A4
    )

    estilos = getSampleStyleSheet()

    elementos = []

    # ==========================================
    # ENCABEZADO
    # ==========================================

    elementos.append(

        Paragraph(
            "RAPEL ECOMMERCE",
            estilos["Title"]
        )
    )

    tipo_entrega = pedido.get("tipo_entrega", "RETIRO")
    elementos.append(
        Paragraph(
            f"Entrega: {escape(str(tipo_entrega))}",
            estilos["Normal"]
        )
    )
    if pedido.get("direccion_envio"):
        elementos.append(
            Paragraph(
                f"Dirección de envío: {escape(str(pedido['direccion_envio']))}",
                estilos["Normal"]
            )
        )

    elementos.append(

        Paragraph(
            f"FACTURA N° {factura['numero']}",
            estilos["Heading2"]
        )
    )

    elementos.append(
        Paragraph(
            "COMPROBANTE NO VÁLIDO COMO FACTURA",
            estilos["Heading3"]
        )
    )

    elementos.append(
        Spacer(
            1,
            15
        )
    )

    elementos.append(

        Paragraph(
            f"Fecha: {factura['fecha']}",
            estilos["Normal"]
        )
    )

    elementos.append(

        Paragraph(
            f"Cliente: {pedido['cliente_email']}",
            estilos["Normal"]
        )
    )

    elementos.append(

        Paragraph(
            f"Pedido: {factura['pedido_id']}",
            estilos["Normal"]
        )
    )

    elementos.append(

        Paragraph(
            f"Estado de Pago: {pedido['estado_pago']}",
            estilos["Normal"]
        )
    )

    elementos.append(
        Spacer(
            1,
            20
        )
    )

    # ==========================================
    # PRODUCTOS
    # ==========================================

    datos = [

        [
            "Código",
            "Producto",
            "Cantidad",
            "Precio",
            "Subtotal"
        ]
    ]

    for item in pedido["items"]:

        datos.append(

            [

                item["codigo"],

                item["nombre"],

                str(item["cantidad"]),

                f"$ {item['precio']}",

                f"$ {item['subtotal']}"
            ]
        )

    tabla = Table(
        datos
    )

    tabla.setStyle(

        TableStyle(

            [

                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, 0),
                    colors.grey
                ),

                (
                    "TEXTCOLOR",
                    (0, 0),
                    (-1, 0),
                    colors.whitesmoke
                ),

                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    1,
                    colors.black
                ),

                (
                    "BACKGROUND",
                    (0, 1),
                    (-1, -1),
                    colors.beige
                )
            ]
        )
    )

    elementos.append(
        tabla
    )

    elementos.append(
        Spacer(
            1,
            20
        )
    )

    # ==========================================
    # TOTALES
    # ==========================================

    elementos.append(

        Paragraph(
            f"Subtotal: $ {pedido['subtotal']}",
            estilos["Normal"]
        )
    )

    elementos.append(

        Paragraph(
            f"Descuento: $ {pedido.get('descuento', 0)}",
            estilos["Normal"]
        )
    )

    elementos.append(

        Paragraph(
            (
                f"IVA incluido (21%): $ {pedido['iva']}"
                if pedido.get("iva_incluido")
                else f"IVA: $ {pedido['iva']}"
            ),
            estilos["Normal"]
        )
    )

    if float(pedido.get("costo_envio", 0) or 0) > 0:
        elementos.append(
            Paragraph(
                f"Envío: $ {pedido['costo_envio']}",
                estilos["Normal"]
            )
        )

    elementos.append(

        Paragraph(
            f"TOTAL: $ {pedido['total']}",
            estilos["Heading2"]
        )
    )

    elementos.append(
        Spacer(
            1,
            30
        )
    )

    elementos.append(

        Paragraph(
            "Gracias por comprar en RAPEL ECOMMERCE",
            estilos["Italic"]
        )
    )

    documento.build(
        elementos
    )

    pdf = buffer.getvalue()

    buffer.close()

    return pdf
    


# ==========================================
# FACTURA ELECTRÓNICA ARCA (CON CAE Y QR)
# ==========================================

def _pesos(valor):
    numero = float(valor or 0)
    texto = f"{numero:,.2f}"
    return "$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _qr_arca(url, tamano=95):
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing

    widget = QrCodeWidget(url)
    widget.barLevel = "M"
    x1, y1, x2, y2 = widget.getBounds()
    ancho, alto = x2 - x1, y2 - y1
    dibujo = Drawing(tamano, tamano, transform=[tamano / ancho, 0, 0, tamano / alto, 0, 0])
    dibujo.add(widget)
    return dibujo


def generar_factura_electronica_pdf(factura, pedido):
    """PDF de la factura electrónica con CAE y el QR de ARCA (RG 4892)."""
    from services.arca_service import fecha_legible

    buffer = BytesIO()
    documento = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=30, rightMargin=30, topMargin=30, bottomMargin=30)
    estilos = getSampleStyleSheet()
    normal = estilos["Normal"]
    chico = estilos["BodyText"].clone("chico", fontSize=8, leading=10)
    p = lambda texto, estilo=normal: Paragraph(escape(str(texto or "")), estilo)  # noqa: E731
    pb = lambda etiqueta, valor, estilo=normal: Paragraph(  # noqa: E731
        f"<b>{escape(etiqueta)}</b> {escape(str(valor or '-'))}", estilo
    )

    emisor = factura.get("emisor", {})
    receptor = factura.get("receptor", {})
    importes = factura.get("importes_fiscales", {})
    letra = factura.get("letra", "")
    elementos = []

    if factura.get("ambiente") != "PRODUCCION":
        elementos.append(Paragraph(
            "<font color='#b91c1c'><b>HOMOLOGACIÓN — COMPROBANTE DE PRUEBA SIN VALIDEZ FISCAL</b></font>",
            estilos["Heading3"],
        ))

    # Encabezado: emisor | letra | comprobante
    estilo_letra = normal.clone("letra_arca", fontName="Helvetica-Bold", fontSize=28, leading=30, alignment=1)
    estilo_cod = normal.clone("cod_arca", fontSize=7, leading=8, alignment=1)
    caja_letra = Table(
        [[Paragraph(escape(letra), estilo_letra)],
         [Paragraph(f"COD. {int(factura.get('cbte_tipo', 0)):03d}", estilo_cod)]],
        colWidths=[50], rowHeights=[38, 14],
    )
    caja_letra.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1.2, colors.black),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    col_emisor = [
        Paragraph(f"<font size=14><b>{escape(emisor.get('razon_social') or 'RAPEL')}</b></font>", normal),
        Spacer(1, 6),
        pb("Domicilio comercial:", emisor.get("domicilio"), chico),
        pb("Condición frente al IVA:", emisor.get("condicion_iva_texto"), chico),
    ]
    col_cbte = [
        Paragraph("<font size=14><b>FACTURA</b></font>", normal),
        Spacer(1, 6),
        pb("Punto de venta / Comp. N°:", factura.get("numero_fiscal"), chico),
        pb("Fecha de emisión:", fecha_legible(factura.get("fecha_comprobante", "")), chico),
        pb("CUIT:", emisor.get("cuit"), chico),
        pb("Ingresos Brutos:", emisor.get("iibb"), chico),
        pb("Inicio de actividades:", emisor.get("inicio_actividades"), chico),
    ]
    encabezado = Table([[col_emisor, caja_letra, col_cbte]], colWidths=[235, 65, 235])
    encabezado.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 0), (1, 0), "CENTER"),
        ("LINEAFTER", (1, 0), (1, 0), 0.5, colors.grey),
        ("LINEBEFORE", (1, 0), (1, 0), 0.5, colors.grey),
    ]))
    elementos += [encabezado, Spacer(1, 8)]

    # Receptor
    documento_receptor = (
        f"{receptor.get('doc_tipo_texto', '')}: {receptor.get('doc_nro')}"
        if int(receptor.get("doc_tipo") or 99) != 99 else "Sin identificar"
    )
    bloque_receptor = Table([
        [pb("Cliente:", receptor.get("nombre") or pedido.get("cliente_email"), chico),
         pb("Documento:", documento_receptor, chico)],
        [pb("Condición frente al IVA:", receptor.get("condicion_iva_texto"), chico),
         pb("Domicilio:", receptor.get("domicilio"), chico)],
        [pb("Condición de venta:", "Contado", chico), pb("Pedido:", factura.get("pedido_id"), chico)],
    ], colWidths=[267, 268])
    bloque_receptor.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, colors.black)]))
    elementos += [bloque_receptor, Spacer(1, 10)]

    # Detalle (en factura A los precios van sin IVA)
    divisor = 1.21 if letra == "A" else 1.0
    filas = [["Código", "Producto", "Cant.", "Precio unit." + (" (s/IVA)" if letra == "A" else ""), "Subtotal"]]
    for item in pedido.get("items", []):
        precio = float(item.get("precio", item.get("precio_unitario", 0)) or 0) / divisor
        subtotal = float(item.get("subtotal", 0) or 0) / divisor
        filas.append([
            p(item.get("codigo", ""), chico), p(item.get("nombre", ""), chico),
            str(item.get("cantidad", "")), _pesos(precio), _pesos(subtotal),
        ])
    envio = float(pedido.get("costo_envio", 0) or 0)
    if envio > 0:
        filas.append(["", p("Envío", chico), "1", _pesos(envio / divisor), _pesos(envio / divisor)])
    tabla = Table(filas, colWidths=[70, 245, 40, 90, 90], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    elementos += [tabla, Spacer(1, 10)]

    descuento = float(pedido.get("descuento", 0) or 0)
    totales = []
    if descuento > 0:
        totales.append(["Descuento" + (" (s/IVA)" if letra == "A" else "") + ":", "- " + _pesos(descuento / divisor)])
    if letra == "A":
        totales += [["Importe neto gravado:", _pesos(importes.get("neto"))],
                    ["IVA 21%:", _pesos(importes.get("iva"))]]
    totales.append(["IMPORTE TOTAL:", _pesos(importes.get("total"))])
    tabla_totales = Table(totales, colWidths=[400, 135])
    tabla_totales.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, -1), (-1, -1), 11),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.black),
    ]))
    elementos.append(tabla_totales)
    if letra == "B":
        elementos += [Spacer(1, 6), Paragraph(
            "<font size=8><b>Régimen de Transparencia Fiscal al Consumidor (Ley 27.743)</b> — "
            f"IVA contenido: {escape(_pesos(importes.get('iva')))}</font>", normal)]
    elementos.append(Spacer(1, 16))

    # Pie: QR + CAE
    datos_cae = [
        Paragraph("<b>Comprobante autorizado por ARCA</b>", normal),
        Spacer(1, 4),
        pb("CAE N°:", factura.get("cae")),
        pb("Fecha de vto. de CAE:", fecha_legible(factura.get("cae_vencimiento", ""))),
        Spacer(1, 4),
        Paragraph("<font size=7>Esta factura electrónica puede verificarse escaneando el código QR "
                  "o en www.afip.gob.ar/fe/qr</font>", normal),
    ]
    pie = Table([[_qr_arca(factura.get("qr_url", "")), datos_cae]], colWidths=[110, 425])
    pie.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    elementos.append(pie)

    documento.build(elementos)
    pdf = buffer.getvalue()
    buffer.close()
    return pdf
