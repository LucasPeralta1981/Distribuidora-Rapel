from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import HTTPException


CENTAVOS = Decimal("0.01")


def es_cliente_mayorista(usuario):
    return bool(
        usuario
        and usuario.get("rol") == "CLIENTE"
        and str(usuario.get("tipo", "B2C")).upper() == "B2B"
    )


def precio_para_usuario(producto, usuario=None):
    valor = producto.get("precio", 0)
    if es_cliente_mayorista(usuario) and producto.get("precio_mayorista") is not None:
        valor = producto["precio_mayorista"]

    try:
        precio = Decimal(str(valor)).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError) as error:
        raise HTTPException(status_code=503, detail="El precio del producto no es válido.") from error

    if not precio.is_finite() or precio < 0:
        raise HTTPException(status_code=503, detail="El precio del producto no es válido.")
    return float(precio)


def producto_para_usuario(producto, usuario=None):
    resultado = dict(producto)
    if "_id" in resultado:
        resultado["_id"] = str(resultado["_id"])

    if usuario and usuario.get("rol") == "ADMIN":
        return resultado

    # La base y el coeficiente de rentabilidad son internos.
    for campo in ("precio_base", "coeficiente", "precio_costo"):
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

    aplica_mayorista = (
        es_cliente_mayorista(usuario)
        and resultado.get("precio_mayorista") is not None
    )
    resultado["precio"] = precio_para_usuario(resultado, usuario)
    resultado["precio_tipo"] = "MAYORISTA" if aplica_mayorista else "MINORISTA"
    resultado.pop("precio_mayorista", None)
    return resultado
