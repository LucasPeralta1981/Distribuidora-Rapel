"""Precio al consumidor = precio_base × coeficiente.

- ``precio_base``: precio de referencia (ej.: precio sugerido de Impotools + IVA).
- ``coeficiente``: rentabilidad. 1.0 deja el precio igual a la base; 1.15 suma 15 %.

Un producto viejo sin ``precio_base`` toma su precio publicado como base y
coeficiente 1.0, así el precio que ve el cliente no cambia hasta que el
administrador modifique algo.
"""

import re
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException


COEFICIENTE_MINIMO = 0.1
COEFICIENTE_MAXIMO = 10.0
REDONDEOS = {"centavos", "peso", "10", "100"}
REDONDEO_POR_DEFECTO = "peso"


def redondear(valor: float, redondeo: str = REDONDEO_POR_DEFECTO) -> float:
    if redondeo not in REDONDEOS:
        raise HTTPException(status_code=400, detail="Redondeo inválido. Usá centavos, peso, 10 o 100.")
    numero = Decimal(str(valor))
    if redondeo == "centavos":
        return float(numero.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    paso = Decimal({"peso": "1", "10": "10", "100": "100"}[redondeo])
    return float((numero / paso).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * paso)


def validar_coeficiente(coeficiente) -> float:
    try:
        valor = float(coeficiente)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="El coeficiente debe ser un número.")
    if not COEFICIENTE_MINIMO <= valor <= COEFICIENTE_MAXIMO:
        raise HTTPException(
            status_code=400,
            detail=f"El coeficiente debe estar entre {COEFICIENTE_MINIMO} y {COEFICIENTE_MAXIMO} (1.0 = sin margen extra).",
        )
    return round(valor, 4)


def coeficiente_desde_porcentaje(porcentaje) -> float:
    """Margen en % sobre el precio base: 35 → 1.35; -10 → 0.90."""
    try:
        valor = float(porcentaje)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="El porcentaje debe ser un número.")
    return validar_coeficiente(1 + valor / 100)


def base_y_coeficiente(producto: dict) -> tuple[float | None, float]:
    """Devuelve la base actual (o el precio publicado si no tiene) y el coeficiente."""
    base = producto.get("precio_base")
    if base is None:
        base = producto.get("precio")
    try:
        base = float(base) if base is not None else None
    except (TypeError, ValueError):
        base = None
    try:
        coeficiente = float(producto.get("coeficiente") or 1.0)
    except (TypeError, ValueError):
        coeficiente = 1.0
    return base, coeficiente


def calcular_cambio(producto: dict, *, precio_base=None, coeficiente=None,
                    redondeo: str = REDONDEO_POR_DEFECTO) -> dict | None:
    """Calcula el nuevo precio; devuelve None si el producto no tiene base posible."""
    base_actual, coeficiente_actual = base_y_coeficiente(producto)
    base = float(precio_base) if precio_base is not None else base_actual
    if base is None:
        return None
    if base < 0:
        raise HTTPException(status_code=400, detail="El precio base no puede ser negativo.")
    coef = validar_coeficiente(coeficiente) if coeficiente is not None else coeficiente_actual
    nuevo = redondear(base * coef, redondeo)
    return {
        "codigo": producto.get("codigo"),
        "nombre": producto.get("nombre"),
        "categoria": producto.get("categoria"),
        "marca": producto.get("marca"),
        "precio_actual": producto.get("precio"),
        "precio_base": round(base, 2),
        "coeficiente_actual": coeficiente_actual,
        "coeficiente": coef,
        "precio_nuevo": nuevo,
    }


def filtro_masivo(*, categoria=None, marca=None, tipo=None, proveedor=None, texto=None,
                  codigos=None) -> dict:
    filtro: dict = {"activo": True}
    exactos = {"categoria": categoria, "marca": marca, "proveedor": proveedor}
    for campo, valor in exactos.items():
        if valor is not None and str(valor).strip() != "":
            filtro[campo] = str(valor).strip()
    if tipo is not None and str(tipo).strip() != "":
        # Rubro/tipo sin distinguir mayúsculas (FRENOS = Frenos), igual que el listado.
        filtro["tipo"] = {"$regex": "^" + re.escape(str(tipo).strip()) + "$", "$options": "i"}
    if texto and texto.strip():
        filtro["nombre"] = {"$regex": re.escape(texto.strip()), "$options": "i"}
    if codigos:
        filtro["codigo"] = {"$in": [str(c).strip() for c in codigos if str(c).strip()]}
    if len(filtro) == 1:
        raise HTTPException(
            status_code=400,
            detail="Elegí al menos un filtro (rubro/categoría, marca, tipo, proveedor, texto o códigos).",
        )
    return filtro
