"""Opciones de compra (combos) de las ofertas del día.

Una oferta (colección ``ofertas``) puede tener ``opciones``: cada una es un
precio final fijo para uno o varios productos del catálogo, por ejemplo
"Sólo la grasa" o "Combo 1: grasa + pistola".

Reglas:
- El precio SIEMPRE sale de la oferta guardada en la base, nunca del cliente.
- Los productos del combo pueden ser "sólo consulta" (aceites, grasas): el
  administrador los puso a propósito en la oferta. Sueltos siguen sin venderse.
- En el carrito el combo es UNA línea (``tipo: "combo"``). En el pedido se
  guarda cada producto como renglón propio (con el precio del combo
  prorrateado) para que stock, "pedir a proveedor", preparación, reportes y
  facturas sigan funcionando por código; además el pedido lleva ``combos``
  con el nombre, el precio y los productos de cada combo.
"""

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId

PREFIJO = "combo-"
ZONA_ARGENTINA = timezone(timedelta(hours=-3))
CENTAVOS = Decimal("0.01")

MAXIMO_OPCIONES = 10
MAXIMO_ITEMS = 10
MAXIMO_CANTIDAD_ITEM = 999
MAXIMO_CANTIDAD_COMBO = 50
LARGO_MAXIMO_NOMBRE = 80
PRECIO_MAXIMO = Decimal("1000000000")

_ID_OPCION = re.compile(r"^[a-f0-9]{8,32}$")


class ComboNoDisponible(Exception):
    """La opción no se puede comprar (vencida, borrada, sin productos...)."""

    def __init__(self, mensaje: str):
        super().__init__(mensaje)
        self.mensaje = mensaje


# ==========================================
# UTILIDADES
# ==========================================

def hoy_argentina() -> str:
    return datetime.now(ZONA_ARGENTINA).date().isoformat()


def nuevo_id_opcion() -> str:
    return uuid.uuid4().hex[:12]


def codigo_linea(oferta_id, opcion_id) -> str:
    return f"{PREFIJO}{oferta_id}-{opcion_id}"


def es_codigo_combo(codigo) -> bool:
    return isinstance(codigo, str) and codigo.startswith(PREFIJO)


def es_combo(item: dict) -> bool:
    return isinstance(item, dict) and (item.get("tipo") == "combo" or es_codigo_combo(item.get("codigo")))


def separar_codigo(codigo: str) -> tuple[str, str]:
    """``combo-<oferta_id>-<opcion_id>`` → (oferta_id, opcion_id)."""
    if not es_codigo_combo(codigo):
        raise ComboNoDisponible("Esta opción de la oferta ya no existe. Quitala del carrito.")
    resto = codigo[len(PREFIJO):]
    oferta_id, _, opcion_id = resto.partition("-")
    if not oferta_id or not opcion_id:
        raise ComboNoDisponible("Esta opción de la oferta ya no existe. Quitala del carrito.")
    return oferta_id, opcion_id


def _fecha_legible(iso: Optional[str]) -> str:
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(iso or "")


def _decimal(valor) -> Decimal:
    try:
        numero = Decimal(str(valor))
    except Exception:
        return Decimal("-1")
    return numero if numero.is_finite() else Decimal("-1")


def oferta_vigente(oferta: dict, hoy: str) -> bool:
    if not oferta or not oferta.get("activa", True):
        return False
    desde, hasta = oferta.get("desde"), oferta.get("hasta")
    if desde and desde > hoy:
        return False
    if hasta and hasta < hoy:
        return False
    return True


# ==========================================
# VALIDAR LO QUE CARGA EL ADMINISTRADOR
# ==========================================

def _limpiar_fecha(valor) -> Optional[str]:
    if valor in (None, ""):
        return None
    try:
        return date.fromisoformat(str(valor).strip()[:10]).isoformat()
    except ValueError:
        raise ValueError("La fecha 'vigente hasta' debe tener el formato AAAA-MM-DD.")


def normalizar_opciones(database, opciones: list, anteriores: Optional[list] = None) -> list[dict]:
    """Valida las opciones de compra que manda el panel. Lanza ValueError con un mensaje claro."""
    if opciones is None:
        opciones = []
    if not isinstance(opciones, list):
        raise ValueError("Las opciones de compra deben ser una lista.")
    if len(opciones) > MAXIMO_OPCIONES:
        raise ValueError(f"Una oferta admite hasta {MAXIMO_OPCIONES} opciones de compra.")

    ids_anteriores = {str(o.get("id")) for o in (anteriores or []) if isinstance(o, dict) and o.get("id")}
    usados = set()
    resultado = []
    for numero, opcion in enumerate(opciones, start=1):
        if not isinstance(opcion, dict):
            raise ValueError(f"La opción {numero} no es válida.")
        nombre = str(opcion.get("nombre") or "").strip()
        if not nombre:
            raise ValueError(f"Poné un nombre a la opción {numero} (por ejemplo 'Combo 1: grasa + pistola').")
        if len(nombre) > LARGO_MAXIMO_NOMBRE:
            raise ValueError(f"El nombre de la opción {numero} admite hasta {LARGO_MAXIMO_NOMBRE} caracteres.")

        items_entrada = opcion.get("items") or []
        if not isinstance(items_entrada, list) or not items_entrada:
            raise ValueError(f"La opción '{nombre}' no tiene productos.")
        if len(items_entrada) > MAXIMO_ITEMS:
            raise ValueError(f"La opción '{nombre}' admite hasta {MAXIMO_ITEMS} productos.")

        cantidades: dict[str, int] = {}
        for item in items_entrada:
            if not isinstance(item, dict):
                raise ValueError(f"Hay un producto inválido en la opción '{nombre}'.")
            codigo = str(item.get("codigo") or "").strip()
            if not codigo:
                raise ValueError(f"Elegí el producto en cada renglón de la opción '{nombre}'.")
            try:
                cantidad = int(item.get("cantidad", 1))
            except (TypeError, ValueError):
                cantidad = 0
            if cantidad < 1 or cantidad > MAXIMO_CANTIDAD_ITEM:
                raise ValueError(f"La cantidad de {codigo} en '{nombre}' debe estar entre 1 y {MAXIMO_CANTIDAD_ITEM}.")
            cantidades[codigo] = cantidades.get(codigo, 0) + cantidad

        items = []
        for codigo, cantidad in cantidades.items():
            producto = database.productos.find_one({"codigo": codigo}, {"codigo": 1, "activo": 1})
            if not producto:
                raise ValueError(f"El producto {codigo} (opción '{nombre}') no existe en el catálogo.")
            if producto.get("activo") is False:
                raise ValueError(f"El producto {codigo} (opción '{nombre}') está dado de baja.")
            items.append({"codigo": codigo, "cantidad": cantidad})

        precio = _decimal(opcion.get("precio"))
        if precio <= 0 or precio >= PRECIO_MAXIMO:
            raise ValueError(f"Poné el precio final de la opción '{nombre}'.")
        precio = precio.quantize(CENTAVOS, rounding=ROUND_HALF_UP)

        hasta = _limpiar_fecha(opcion.get("hasta"))

        opcion_id = str(opcion.get("id") or "").strip().lower()
        if not (_ID_OPCION.match(opcion_id) and opcion_id in ids_anteriores) or opcion_id in usados:
            opcion_id = nuevo_id_opcion()
        usados.add(opcion_id)

        resultado.append({
            "id": opcion_id,
            "nombre": nombre,
            "items": items,
            "precio": float(precio),
            "hasta": hasta,
        })
    return resultado


# ==========================================
# RESOLVER UNA OPCIÓN (carrito, checkout, pedido)
# ==========================================

def buscar_opcion(oferta: dict, opcion_id: str) -> Optional[dict]:
    for opcion in (oferta or {}).get("opciones") or []:
        if isinstance(opcion, dict) and str(opcion.get("id")) == str(opcion_id):
            return opcion
    return None


def resolver(database, oferta_id: str, opcion_id: str, hoy: Optional[str] = None) -> dict:
    """Devuelve la opción lista para vender, con precio de la base. Lanza ComboNoDisponible."""
    hoy = hoy or hoy_argentina()
    try:
        _id = ObjectId(str(oferta_id))
    except (InvalidId, TypeError):
        raise ComboNoDisponible("Esta opción de la oferta ya no existe. Quitala del carrito.")
    oferta = database.ofertas.find_one({"_id": _id}, {"imagen": 0})
    opcion = buscar_opcion(oferta, opcion_id) if oferta else None
    if not oferta or not opcion:
        raise ComboNoDisponible("Esta opción de la oferta ya no existe. Quitala del carrito.")

    nombre = str(opcion.get("nombre") or "Combo")
    if not oferta_vigente(oferta, hoy):
        raise ComboNoDisponible(f"La oferta de «{nombre}» ya no está vigente. Quitala del carrito.")
    if opcion.get("hasta") and str(opcion["hasta"]) < hoy:
        raise ComboNoDisponible(
            f"La opción «{nombre}» venció el {_fecha_legible(opcion['hasta'])}. Quitala del carrito."
        )

    precio = _decimal(opcion.get("precio"))
    if precio <= 0:
        raise ComboNoDisponible(f"La opción «{nombre}» no tiene un precio válido.")

    componentes = []
    for item in opcion.get("items") or []:
        codigo = str((item or {}).get("codigo") or "")
        try:
            cantidad = int((item or {}).get("cantidad", 0))
        except (TypeError, ValueError):
            cantidad = 0
        producto = database.productos.find_one({"codigo": codigo, "activo": {"$ne": False}}) if codigo else None
        if not producto or cantidad <= 0:
            raise ComboNoDisponible(f"Un producto de «{nombre}» ya no está disponible. Quitala del carrito.")
        componentes.append({"producto": producto, "codigo": codigo, "cantidad": cantidad})
    if not componentes:
        raise ComboNoDisponible(f"La opción «{nombre}» no tiene productos.")

    return {
        "codigo": codigo_linea(oferta["_id"], opcion["id"]),
        "oferta_id": str(oferta["_id"]),
        "opcion_id": str(opcion["id"]),
        "nombre": nombre,
        "oferta_titulo": oferta.get("titulo"),
        "precio": precio.quantize(CENTAVOS, rounding=ROUND_HALF_UP),
        "hasta": opcion.get("hasta") or oferta.get("hasta"),
        "componentes": componentes,
    }


def resolver_codigo(database, codigo: str, hoy: Optional[str] = None) -> dict:
    oferta_id, opcion_id = separar_codigo(codigo)
    return resolver(database, oferta_id, opcion_id, hoy)


def hay_stock(resuelto: dict, cantidad_combos: int) -> bool:
    """Los productos "a pedido" siempre se pueden vender; el resto necesita stock."""
    for componente in resuelto["componentes"]:
        producto = componente["producto"]
        if producto.get("a_pedido"):
            continue
        if (producto.get("stock") or 0) < componente["cantidad"] * cantidad_combos:
            return False
    return True


def _componentes_publicos(resuelto: dict) -> list[dict]:
    return [
        {
            "codigo": c["codigo"],
            "sku": c["producto"].get("sku", c["codigo"]),
            "nombre": c["producto"].get("nombre", c["codigo"]),
            "cantidad": c["cantidad"],
        }
        for c in resuelto["componentes"]
    ]


def linea_carrito(resuelto: dict, cantidad: int) -> dict:
    precio = resuelto["precio"]
    return {
        "tipo": "combo",
        "codigo": resuelto["codigo"],
        "sku": "COMBO",
        "oferta_id": resuelto["oferta_id"],
        "opcion_id": resuelto["opcion_id"],
        "nombre": resuelto["nombre"],
        "oferta_titulo": resuelto.get("oferta_titulo"),
        "componentes": _componentes_publicos(resuelto),
        "hasta": resuelto.get("hasta"),
        "precio": float(precio),
        "cantidad": cantidad,
        "subtotal": float((precio * cantidad).quantize(CENTAVOS)),
    }


def _repartir(total_centavos: int, pesos: list[Decimal]) -> list[int]:
    """Reparte centavos en proporción a los pesos (resto mayor), suma exacta."""
    if not pesos:
        return []
    suma = sum(pesos)
    if suma <= 0:
        pesos = [Decimal(1)] * len(pesos)
        suma = Decimal(len(pesos))
    exactos = [Decimal(total_centavos) * p / suma for p in pesos]
    enteros = [int(x) for x in exactos]
    faltan = total_centavos - sum(enteros)
    orden = sorted(range(len(pesos)), key=lambda i: exactos[i] - enteros[i], reverse=True)
    for i in orden[:faltan]:
        enteros[i] += 1
    return enteros


def renglones_pedido(resuelto: dict, cantidad: int, linea: int) -> tuple[list[dict], dict]:
    """Renglones del pedido (uno por producto) y el resumen del combo."""
    subtotal = (resuelto["precio"] * cantidad).quantize(CENTAVOS)
    total_centavos = int((subtotal * 100).to_integral_value(rounding=ROUND_HALF_UP))
    pesos = []
    for c in resuelto["componentes"]:
        precio_lista = _decimal(c["producto"].get("precio"))
        pesos.append(max(precio_lista, Decimal(0)) * c["cantidad"])
    if sum(pesos) <= 0:
        pesos = [Decimal(c["cantidad"]) for c in resuelto["componentes"]]
    repartidos = _repartir(total_centavos, pesos)

    datos_combo = {
        "linea": linea,
        "codigo": resuelto["codigo"],
        "oferta_id": resuelto["oferta_id"],
        "opcion_id": resuelto["opcion_id"],
        "nombre": resuelto["nombre"],
    }
    renglones = []
    for componente, centavos in zip(resuelto["componentes"], repartidos):
        producto = componente["producto"]
        unidades = componente["cantidad"] * cantidad
        sub = (Decimal(centavos) / 100).quantize(CENTAVOS)
        unitario = (sub / unidades).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
        renglones.append({
            "codigo": producto["codigo"],
            "sku": producto.get("sku", producto["codigo"]),
            "nombre": producto.get("nombre", producto["codigo"]),
            "precio": float(unitario),
            "precio_unitario": float(unitario),
            "cantidad": unidades,
            "subtotal": float(sub),
            "iva": producto.get("iva", 21) if producto.get("iva") is not None else 21,
            "combo": dict(datos_combo),
        })

    resumen = {
        **datos_combo,
        "oferta_titulo": resuelto.get("oferta_titulo"),
        "precio": float(resuelto["precio"]),
        "cantidad": cantidad,
        "subtotal": float(subtotal),
        "items": _componentes_publicos(resuelto),
    }
    return renglones, resumen


# ==========================================
# LO QUE VE LA TIENDA
# ==========================================

def opciones_publicas(database, oferta: dict, hoy: Optional[str] = None) -> list[dict]:
    """Opciones comprables hoy (las vencidas o con productos faltantes no se muestran)."""
    hoy = hoy or hoy_argentina()
    resultado = []
    for opcion in oferta.get("opciones") or []:
        if not isinstance(opcion, dict) or not opcion.get("id"):
            continue
        try:
            resuelto = resolver(database, oferta["_id"], opcion["id"], hoy)
        except ComboNoDisponible:
            continue
        resultado.append({
            "id": resuelto["opcion_id"],
            "codigo": resuelto["codigo"],
            "nombre": resuelto["nombre"],
            "precio": float(resuelto["precio"]),
            "hasta": opcion.get("hasta"),
            "items": [
                {"codigo": c["codigo"], "nombre": c["nombre"], "cantidad": c["cantidad"]}
                for c in _componentes_publicos(resuelto)
            ],
        })
    return resultado


def opciones_admin(database, oferta: dict, hoy: Optional[str] = None) -> list[dict]:
    hoy = hoy or hoy_argentina()
    resultado = []
    for opcion in oferta.get("opciones") or []:
        if not isinstance(opcion, dict):
            continue
        items = []
        for item in opcion.get("items") or []:
            producto = database.productos.find_one(
                {"codigo": item.get("codigo")}, {"nombre": 1, "activo": 1, "venta_habilitada": 1}
            )
            items.append({
                "codigo": item.get("codigo"),
                "cantidad": item.get("cantidad", 1),
                "nombre": (producto or {}).get("nombre"),
                "existe": bool(producto) and producto.get("activo") is not False,
                "solo_consulta": bool(producto) and producto.get("venta_habilitada") is False,
            })
        vencida = bool(opcion.get("hasta")) and str(opcion["hasta"]) < hoy
        resultado.append({
            "id": opcion.get("id"),
            "nombre": opcion.get("nombre"),
            "precio": opcion.get("precio"),
            "hasta": opcion.get("hasta"),
            "vencida": vencida,
            "items": items,
        })
    return resultado
