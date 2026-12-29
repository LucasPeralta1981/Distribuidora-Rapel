"""Precio mayorista (clientes B2B) por reglas de marca y rubro.

Orden de prioridad para un cliente B2B (de mayor a menor):

1. ``precio_mayorista`` cargado a mano en el producto (número >= 0).
   Es una decisión explícita del admin para ese artículo, así que gana
   sobre cualquier regla.
2. Regla de la marca + rubro: la regla activa más específica que coincide.
   Especificidad = cantidad de condiciones además de la marca
   (categoría, subcategoría, palabras en el nombre). A igual especificidad
   gana el MENOR descuento (criterio conservador).
3. Regla general de la marca (sin otras condiciones).
4. Sin regla ni precio manual: paga el precio público.

Piso: el precio mayorista nunca queda por debajo del costo cuando el costo
se conoce (oferta de proveedor activa más barata con costo, o
``precio_costo`` del producto). Si el cálculo da menos, queda en el costo
redondeado hacia arriba a peso entero. El piso vale también para el precio
manual.

Redondeo de las reglas: precio público × (1 − %/100), a peso entero
(mitad hacia arriba). Ej.: $11.538 con 25 % → $8.654.

Cálculo AL VUELO: el precio mayorista por regla no se guarda en el
producto; se calcula cada vez desde el precio público vigente. Así sobrevive
a las actualizaciones de listas de proveedores (que reescriben ``precio``)
sin pasos extra, y un cambio de regla rige enseguida. Las reglas se leen de
la colección ``reglas_mayorista`` con un caché corto en memoria.

Si la colección no existe o falla la lectura, no se aplica ninguna regla
(el precio queda exactamente como antes).
"""

import logging
import math
import re
import threading
import time
import unicodedata
from decimal import Decimal, ROUND_HALF_UP

import pymongo

from database.mongodb import db

logger = logging.getLogger(__name__)

COLECCION = "reglas_mayorista"
CACHE_SEGUNDOS = 30
MAXIMO_PORCENTAJE = Decimal("90")
PESO = Decimal("1")

_cache = {"reglas": None, "hasta": 0.0}
_candado = threading.Lock()
# Si la base no responde, no se reintenta durante un rato (cortacircuito):
# el precio cae al precio público/manual sin demorar cada pedido.
_falla: dict = {}  # id(base) -> hasta cuándo no reintentar
SEGUNDOS_TRAS_FALLA = 30
TIMEOUT_SEGUNDOS = 3


def _base_caida(database) -> bool:
    return time.monotonic() < _falla.get(id(database), 0.0)


def _marcar_falla(database):
    _falla[id(database)] = time.monotonic() + SEGUNDOS_TRAS_FALLA


# ---------------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------------

def normalizar(texto) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().lower()


def palabras(contiene) -> list[str]:
    """``"batería, inalámbrico"`` → ``["bateria", "inalambrico"]``."""
    if isinstance(contiene, (list, tuple)):
        partes = contiene
    else:
        partes = str(contiene or "").split(",")
    return [p for p in (normalizar(x) for x in partes) if p]


# ---------------------------------------------------------------------------
# Reglas
# ---------------------------------------------------------------------------

def _porcentaje(regla) -> Decimal:
    try:
        valor = Decimal(str(regla.get("porcentaje", 0)))
    except Exception:
        return Decimal("0")
    if not valor.is_finite() or valor <= 0:
        return Decimal("0")
    return min(valor, MAXIMO_PORCENTAJE)


def marca_de(producto) -> str:
    """Marca normalizada; como el catálogo, infiere EMTOP en productos de
    Impotools sin marca cuyo código empieza con E + letra."""
    marca = normalizar(producto.get("marca"))
    if marca and marca != "string":
        return marca
    codigo = str(producto.get("codigo") or "")
    if normalizar(producto.get("proveedor")) == "impotools" and re.match(r"^E[A-Z]", codigo):
        return "emtop"
    return ""


def especificidad(regla) -> int:
    return sum(1 for campo in ("categoria", "subcategoria") if normalizar(regla.get(campo))) + (
        1 if palabras(regla.get("contiene")) else 0
    )


def coincide(regla, producto) -> bool:
    if not regla.get("activo", True) or _porcentaje(regla) <= 0:
        return False
    marca = normalizar(regla.get("marca"))
    if not marca or marca != marca_de(producto):
        return False
    categoria = normalizar(regla.get("categoria"))
    if categoria and categoria != normalizar(producto.get("categoria")):
        return False
    subcategoria = normalizar(regla.get("subcategoria"))
    if subcategoria and subcategoria != normalizar(producto.get("tipo")):
        return False
    lista = palabras(regla.get("contiene"))
    if lista:
        nombre = normalizar(producto.get("nombre"))
        if not any(p in nombre for p in lista):
            return False
    return True


def regla_para(producto, reglas):
    candidatas = [r for r in reglas or [] if coincide(r, producto)]
    if not candidatas:
        return None
    return sorted(candidatas, key=lambda r: (-especificidad(r), _porcentaje(r), str(r.get("_id", ""))))[0]


def invalidar_cache():
    with _candado:
        _cache["reglas"] = None
        _cache["hasta"] = 0.0
        _falla.clear()


def reglas_activas(database=None) -> list[dict]:
    """Reglas activas (con caché de ``CACHE_SEGUNDOS``)."""
    if database is not None:
        return _leer(database)
    ahora = time.monotonic()
    with _candado:
        if _cache["reglas"] is not None and ahora < _cache["hasta"]:
            return _cache["reglas"]
    reglas = _leer(db)
    with _candado:
        _cache["reglas"] = reglas
        _cache["hasta"] = time.monotonic() + CACHE_SEGUNDOS
    return reglas


def _leer(database) -> list[dict]:
    if _base_caida(database):
        return []
    try:
        coleccion = getattr(database, COLECCION, None)
        if coleccion is None:
            return []
        with pymongo.timeout(TIMEOUT_SEGUNDOS):
            return [r for r in coleccion.find({"activo": True}) if isinstance(r, dict)]
    except Exception as error:  # sin reglas = precio como antes
        _marcar_falla(database)
        logger.warning("No se pudieron leer las reglas mayoristas: %s", type(error).__name__)
        return []


# ---------------------------------------------------------------------------
# Costo
# ---------------------------------------------------------------------------

def _numero_positivo(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    if not math.isfinite(valor) or valor <= 0:
        return None
    return float(valor)


def codigos_costo(producto) -> list[str]:
    codigos = [producto.get("codigo")]
    if producto.get("maestro_codigo"):
        codigos.append(producto["maestro_codigo"])
    return [c for c in codigos if c]


def costos_por_codigo(codigos, database=None) -> dict:
    """{codigo: costo mínimo de sus ofertas activas} en una sola consulta por lote."""
    database = db if database is None else database
    codigos = sorted({c for c in codigos if c})
    resultado: dict = {}
    if not codigos or _base_caida(database):
        return resultado
    try:
        coleccion = getattr(database, "ofertas_proveedor")
        for inicio in range(0, len(codigos), 1000):
            lote = codigos[inicio:inicio + 1000]
            with pymongo.timeout(TIMEOUT_SEGUNDOS * 3):
                cursor = coleccion.find(
                    {"producto_codigo": {"$in": lote}, "activo": {"$ne": False}},
                    {"producto_codigo": 1, "costo": 1},
                )
                for oferta in cursor:
                    costo = _numero_positivo(oferta.get("costo"))
                    codigo = oferta.get("producto_codigo")
                    if costo is not None and codigo:
                        resultado[codigo] = min(costo, resultado.get(codigo, costo))
    except Exception as error:
        _marcar_falla(database)
        logger.warning("No se pudieron leer costos de proveedor: %s", type(error).__name__)
    return resultado


def costo_de(producto, costos=None, database=None):
    """Mejor costo conocido: oferta activa más barata, si no ``precio_costo``."""
    if costos is None:
        costos = costos_por_codigo(codigos_costo(producto), database)
    valores = [costos[c] for c in codigos_costo(producto) if c in costos]
    if valores:
        return min(valores)
    return _numero_positivo(producto.get("precio_costo"))


# ---------------------------------------------------------------------------
# Precio
# ---------------------------------------------------------------------------

def _manual(producto):
    valor = producto.get("precio_mayorista")
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    if not math.isfinite(valor) or valor < 0:
        return None
    return Decimal(str(valor))


def precio_por_regla(precio_publico, porcentaje) -> Decimal:
    precio = Decimal(str(precio_publico))
    factor = Decimal("1") - Decimal(str(porcentaje)) / 100
    return (precio * factor).quantize(PESO, rounding=ROUND_HALF_UP)


def aplicar_piso(valor: Decimal, costo):
    """Devuelve (valor, topeado)."""
    if costo is None or valor >= Decimal(str(costo)):
        return valor, False
    return Decimal(math.ceil(costo)), True


def calcular(producto, reglas=None, costos=None, database=None) -> dict:
    """Precio mayorista de un producto.

    Devuelve ``{"precio": Decimal | None, "origen": "manual" | "regla" | None,
    "regla": dict | None, "topeado_por_costo": bool, "costo": float | None}``.
    ``precio`` None = paga el precio público.
    """
    vacio = {"precio": None, "origen": None, "regla": None, "topeado_por_costo": False, "costo": None}
    manual = _manual(producto)
    regla = None
    if manual is None:
        if reglas is None:
            reglas = reglas_activas(database)
        regla = regla_para(producto, reglas)
        if regla is None:
            return vacio
        try:
            publico = Decimal(str(producto.get("precio", 0)))
        except Exception:
            return vacio
        if not publico.is_finite() or publico <= 0:
            return vacio
        valor = precio_por_regla(publico, _porcentaje(regla))
        origen = "regla"
    else:
        valor = manual
        origen = "manual"
    costo = costo_de(producto, costos, database)
    valor, topeado = aplicar_piso(valor, costo)
    return {"precio": valor, "origen": origen, "regla": regla, "topeado_por_costo": topeado, "costo": costo}


class Contexto:
    """Reglas y costos precargados para un lote (listados del catálogo)."""

    def __init__(self, reglas=None, costos=None):
        self.reglas = reglas
        self.costos = costos

    @classmethod
    def para_lote(cls, documentos, database=None):
        reglas = reglas_activas(database)
        codigos = []
        for doc in documentos:
            if _manual(doc) is not None or regla_para(doc, reglas) is not None:
                codigos.extend(codigos_costo(doc))
        costos = costos_por_codigo(codigos, database) if codigos else {}
        return cls(reglas, costos)
