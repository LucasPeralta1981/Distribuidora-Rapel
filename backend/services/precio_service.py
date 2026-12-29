from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import HTTPException

from services import mayorista_service


CENTAVOS = Decimal("0.01")
ALICUOTA_IVA = Decimal("0.21")


def desglosar_iva_incluido(total_con_iva, alicuota=ALICUOTA_IVA):
    """Separa un importe que YA incluye IVA en (neto gravado, IVA contenido).

    No suma impuestos: neto = total / (1 + alícuota) e IVA = total - neto,
    de modo que neto + IVA es exactamente el importe recibido.
    """
    total = Decimal(str(total_con_iva)).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    if total <= 0:
        return Decimal("0.00"), Decimal("0.00")
    neto = (total / (Decimal("1") + Decimal(str(alicuota)))).quantize(
        CENTAVOS, rounding=ROUND_HALF_UP
    )
    return neto, total - neto


def es_cliente_mayorista(usuario):
    return bool(
        isinstance(usuario, dict)
        and usuario.get("rol") == "CLIENTE"
        and str(usuario.get("tipo", "B2C")).upper() == "B2B"
    )


def precio_para_usuario(producto, usuario=None, contexto=None):
    """Precio que paga este usuario (B2B: ver ``mayorista_service``)."""
    valor = producto.get("precio", 0)
    if es_cliente_mayorista(usuario):
        mayorista = mayorista_service.calcular(
            producto,
            reglas=getattr(contexto, "reglas", None),
            costos=getattr(contexto, "costos", None),
        )
        if mayorista["precio"] is not None:
            valor = mayorista["precio"]

    return _validar(valor)


def _validar(valor):
    try:
        precio = Decimal(str(valor)).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError) as error:
        raise HTTPException(status_code=503, detail="El precio del producto no es válido.") from error

    if not precio.is_finite() or precio < 0:
        raise HTTPException(status_code=503, detail="El precio del producto no es válido.")
    return float(precio)


def producto_para_usuario(producto, usuario=None, contexto=None):
    resultado = dict(producto)
    if "_id" in resultado:
        resultado["_id"] = str(resultado["_id"])

    if usuario and usuario.get("rol") == "ADMIN":
        return resultado

    # La base y el coeficiente de rentabilidad son internos.
    for campo in ("precio_base", "coeficiente", "precio_costo", "maestro_codigo"):
        resultado.pop(campo, None)

    if resultado.get("venta_habilitada") is False:
        for campo in ("precio", "precio_lista", "precio_oferta", "precio_mayorista",
                      "precio_costo", "precios_por_cantidad", "precio_final"):
            resultado.pop(campo, None)
        resultado["solo_consulta"] = True

    try:
        if float(resultado.get("stock", 0) or 0) < 0:
            resultado["stock"] = 0
    except (TypeError, ValueError):
        resultado["stock"] = 0

    if resultado.get("solo_consulta"):
        return resultado

    aplica_mayorista = False
    if es_cliente_mayorista(usuario):
        # Con el documento original: el costo es el piso antes de ocultarlo.
        mayorista = mayorista_service.calcular(
            producto,
            reglas=getattr(contexto, "reglas", None),
            costos=getattr(contexto, "costos", None),
        )
        aplica_mayorista = mayorista["precio"] is not None
        if aplica_mayorista:
            resultado["precio"] = _validar(mayorista["precio"])
        else:
            resultado["precio"] = precio_para_usuario(resultado, None)
    else:
        resultado["precio"] = precio_para_usuario(resultado, usuario)
    resultado["precio_tipo"] = "MAYORISTA" if aplica_mayorista else "MINORISTA"
    resultado.pop("precio_mayorista", None)
    return resultado


def contexto_para(documentos, usuario=None):
    """Precarga reglas y costos de un lote, sólo si el usuario es mayorista."""
    if not es_cliente_mayorista(usuario):
        return None
    return mayorista_service.Contexto.para_lote(documentos)


def productos_para_usuario(documentos, usuario=None):
    documentos = list(documentos)
    contexto = contexto_para(documentos, usuario)
    return [producto_para_usuario(doc, usuario, contexto) for doc in documentos]
