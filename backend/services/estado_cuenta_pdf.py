"""PDF del estado de cuenta corriente (admin-hoy). Mismo archivo para el admin y el cliente."""

from datetime import datetime, timezone, timedelta
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from services.pdf_service import RUTA_LOGO

AZUL = colors.HexColor("#243f8c")
GRIS = colors.HexColor("#4b5563")
LINEA = colors.HexColor("#c7cfdf")
FONDO = colors.HexColor("#eef2fa")
ROJO = colors.HexColor("#b91c1c")
ZONA_AR = timezone(timedelta(hours=-3))

E_NORMAL = ParagraphStyle("n", fontName="Helvetica", fontSize=9, leading=12)
E_CHICO = ParagraphStyle("c", fontName="Helvetica", fontSize=8, leading=10, textColor=GRIS)
E_TITULO = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=AZUL)
E_SUB = ParagraphStyle("s", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=AZUL, spaceBefore=8, spaceAfter=4)


def _pesos(valor) -> str:
    try:
        numero = float(valor or 0)
    except (TypeError, ValueError):
        numero = 0.0
    texto = f"{abs(numero):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if numero < 0 else ''}$ {texto}"


def _fecha(iso) -> str:
    if not iso:
        return "-"
    try:
        fecha = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return str(iso)
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone(ZONA_AR).strftime("%d/%m/%Y")


def _p(texto, estilo=E_NORMAL):
    return Paragraph(escape(str(texto or "")), estilo)


def _tabla(filas, anchos, alinear_derecha=()):
    tabla = Table(filas, colWidths=anchos, repeatRows=1)
    estilo = [
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINEA),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for columna in alinear_derecha:
        estilo.append(("ALIGN", (columna, 0), (columna, -1), "RIGHT"))
    tabla.setStyle(TableStyle(estilo))
    return tabla


def generar_estado_cuenta_pdf(datos: dict) -> bytes:
    salida = BytesIO()
    doc = SimpleDocTemplate(salida, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm,
                            title="Estado de cuenta corriente", author="R.A.P.E.L")
    ancho = A4[0] - 32 * mm
    partes = []

    try:
        logo = Image(RUTA_LOGO, width=34 * mm, height=34 * mm * 0.42, kind="proportional")
    except Exception:
        logo = _p("R.A.P.E.L", E_TITULO)
    encabezado = Table([[logo, [
        _p("Estado de cuenta corriente", E_TITULO),
        _p(f"Emitido el {_fecha(datos.get('generado'))}", E_CHICO),
        _p("R.A.P.E.L · Repuestos, accesorios y herramientas · Tandil", E_CHICO),
    ]]], colWidths=[40 * mm, ancho - 40 * mm])
    encabezado.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    partes += [encabezado, Spacer(1, 6)]

    cliente = " · ".join(x for x in [datos.get("empresa"), datos.get("nombre"), datos.get("email")] if x)
    partes.append(_p(f"<b>Cliente:</b> {escape(cliente)}".replace("&lt;b&gt;", ""), E_NORMAL))
    partes[-1] = Paragraph(f"<b>Cliente:</b> {escape(cliente)}", E_NORMAL)
    partes.append(Spacer(1, 6))

    resumen = [
        ["Límite de crédito", "Saldo", "Disponible", "Vencido", "Por vencer", "Plazo"],
        [_pesos(datos.get("limite_credito")), _pesos(datos.get("saldo")), _pesos(datos.get("disponible")),
         _pesos(datos.get("vencido")), _pesos(datos.get("por_vencer")), f"{datos.get('plazo_dias', 30)} días"],
    ]
    tabla_resumen = Table(resumen, colWidths=[ancho / 6] * 6)
    tabla_resumen.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, 0), 7.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), GRIS),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 10),
        ("TEXTCOLOR", (3, 1), (3, 1), ROJO if float(datos.get("vencido") or 0) > 0 else colors.black),
        ("BACKGROUND", (0, 0), (-1, -1), FONDO),
        ("BOX", (0, 0), (-1, -1), 0.6, LINEA),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    partes += [tabla_resumen]
    if float(datos.get("saldo") or 0) < 0:
        partes.append(_p("Saldo negativo = saldo a favor del cliente.", E_CHICO))

    pendientes = datos.get("pedidos_pendientes") or []
    partes.append(_p("Compras pendientes de pago", E_SUB))
    if pendientes:
        filas = [["Pedido", "Fecha", "Total", "Pendiente", "Vence", "Estado"]]
        for fila in pendientes:
            filas.append([
                f"#{str(fila.get('pedido_id', ''))[-8:].upper()}", _fecha(fila.get("fecha")), _pesos(fila.get("total")),
                _pesos(fila.get("pendiente")), _fecha(fila.get("vencimiento")),
                f"Vencido hace {fila.get('dias', 0)} días" if fila.get("vencido") else f"Vence en {fila.get('dias', 0)} días",
            ])
        partes.append(_tabla(filas, [24 * mm, 22 * mm, 30 * mm, 30 * mm, 22 * mm, ancho - 128 * mm], (2, 3)))
    else:
        partes.append(_p("No hay compras pendientes.", E_CHICO))

    partes.append(_p("Movimientos", E_SUB))
    movimientos = datos.get("movimientos") or []
    if movimientos:
        filas = [["Fecha", "Concepto", "Debe", "Haber", "Saldo"]]
        for m in movimientos:
            concepto = m.get("detalle") or m.get("tipo_texto") or ""
            if m.get("medio_pago"):
                concepto = f"{concepto} ({str(m['medio_pago']).lower().replace('_', ' ')})"
            filas.append([_fecha(m.get("fecha")), _p(concepto, E_NORMAL),
                          _pesos(m["debe"]) if m.get("debe") else "", _pesos(m["haber"]) if m.get("haber") else "",
                          _pesos(m.get("saldo"))])
        partes.append(_tabla(filas, [22 * mm, ancho - 112 * mm, 30 * mm, 30 * mm, 30 * mm], (2, 3, 4)))
    else:
        partes.append(_p("Todavía no hay movimientos.", E_CHICO))

    partes += [Spacer(1, 10), _p("Documento informativo, no válido como factura. Ante cualquier diferencia, escribinos por WhatsApp.", E_CHICO)]
    doc.build(partes)
    return salida.getvalue()
