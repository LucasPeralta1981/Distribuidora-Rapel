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
    
