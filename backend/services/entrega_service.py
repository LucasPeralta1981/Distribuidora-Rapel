"""Plazos de entrega por proveedor (logística) y su resumen para la tienda.

La configuración vive en un único documento de ``configuracion``
(``_id: "logistica_proveedores"``). Si todavía no existe, se usan los valores
por defecto de abajo (no hace falta escribir nada en la base para que la
tienda muestre los plazos).

Cada proveedor tiene:

- ``proveedor``: nombre como aparece en el campo ``proveedor`` de los productos.
- ``alias``: otros nombres con que puede aparecer (ej.: "Castelli").
- ``ciudad``: de dónde sale el pedido (sólo informativo para el panel).
- ``hora_corte``: "HH:MM" hasta cuándo se puede pedir (vacío = a cualquier hora).
- ``plazo``: ``inmediato`` | ``mismo_dia`` | ``dia_siguiente``.
- ``texto_cliente``: complemento para el cliente (ej.: "a la tarde, aprox. 17 h").
- ``flete_bulto``: costo del flete por bulto. INTERNO: nunca sale en la tienda.

Por producto se puede pisar el plazo con ``plazo_entrega`` (ej.: lubricantes
de Castelli que están en Tandil → ``inmediato``).

El texto final ("Pedí antes de las 12 h y llega hoy a la tarde") lo arma el
frontend con la hora actual de Argentina (``frontend/src/lib/entregas.mjs``);
el backend sólo manda el plazo que corresponde a cada producto.
"""

import copy
import re
import unicodedata

ID_LOGISTICA = "logistica_proveedores"

PLAZOS = ("inmediato", "mismo_dia", "dia_siguiente")
PLAZOS_PRODUCTO = ("",) + PLAZOS  # "" = el del proveedor

ETIQUETAS_PLAZO = {
    "inmediato": "Entrega inmediata",
    "mismo_dia": "Mismo día",
    "dia_siguiente": "Día siguiente",
}

# Datos que pasó Lucas (31/12/2026). Editables desde el panel.
PROVEEDORES_POR_DEFECTO = [
    {
        "proveedor": "Impotools",
        "alias": [],
        "ciudad": "Olavarría",
        "hora_corte": "11:00",
        "plazo": "mismo_dia",
        "texto_cliente": "a la tardecita",
        "flete_bulto": 15000,
        "notas": "Pedido a la mañana: llega el mismo día a la tardecita o al día siguiente. A veces entra más de un pedido por bulto.",
    },
    {
        "proveedor": "Pichetto",
        "alias": [],
        "ciudad": "Mar del Plata",
        "hora_corte": "12:00",
        "plazo": "mismo_dia",
        "texto_cliente": "a la tarde (aprox. 17 h)",
        "flete_bulto": 20000,
        "notas": "",
    },
    {
        "proveedor": "Icepar",
        "alias": [],
        "ciudad": "Mar del Plata",
        "hora_corte": "12:00",
        "plazo": "mismo_dia",
        "texto_cliente": "a la tarde (aprox. 17 h)",
        "flete_bulto": 20000,
        "notas": "",
    },
    {
        "proveedor": "Matías Castelli",
        "alias": ["Castelli"],
        "ciudad": "Tandil",
        "hora_corte": "",
        "plazo": "dia_siguiente",
        "texto_cliente": "",
        "flete_bulto": 0,
        "notas": "Lubricantes y grasas. Lo que está en Tandil se marca por producto como entrega inmediata.",
    },
]

CONFIG_POR_DEFECTO = {
    "proveedores": PROVEEDORES_POR_DEFECTO,
    # Fechas "AAAA-MM-DD" que se suman a los feriados nacionales (puentes, etc.).
    "feriados_extra": [],
}

# Feriados nacionales (Ley 27.399). 2027: trasladables según el art. 6;
# el 20/11/2027 (sábado) puede moverse por decreto: se ajusta con feriados_extra.
FERIADOS_NACIONALES = (
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-03-24", "2026-04-02", "2026-04-03",
    "2026-05-01", "2026-05-25", "2026-06-15", "2026-06-20", "2026-07-09", "2026-08-17",
    "2026-10-12", "2026-11-23", "2026-12-08", "2026-12-25",
    "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-24", "2027-03-26", "2027-04-02",
    "2027-05-01", "2027-05-25", "2027-06-20", "2027-06-21", "2027-07-09", "2027-08-16",
    "2027-10-11", "2027-11-20", "2027-12-08", "2027-12-25",
)

_HORA = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def normalizar(texto) -> str:
    descompuesto = unicodedata.normalize("NFD", str(texto or ""))
    sin_acentos = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_acentos.lower()).strip()


def hora_valida(valor) -> str:
    """Devuelve "HH:MM" o "" (vacío = sin hora de corte). Lanza ValueError si es inválida."""
    texto = str(valor or "").strip().replace(".", ":")
    if not texto:
        return ""
    if re.fullmatch(r"\d{1,2}", texto):
        texto = f"{texto}:00"
    coincide = _HORA.match(texto)
    if not coincide:
        raise ValueError(f"La hora de corte '{valor}' no es válida (usá HH:MM, ej.: 12:00).")
    return f"{int(coincide.group(1)):02d}:{coincide.group(2)}"


def limpiar_proveedor(datos: dict) -> dict:
    nombre = str(datos.get("proveedor") or "").strip()
    if len(nombre) < 2:
        raise ValueError("Cada proveedor necesita un nombre.")
    plazo = str(datos.get("plazo") or "").strip()
    if plazo not in PLAZOS:
        raise ValueError(f"Plazo inválido para {nombre}: elegí inmediato, mismo día o día siguiente.")
    try:
        flete = float(datos.get("flete_bulto") or 0)
    except (TypeError, ValueError) as error:
        raise ValueError(f"El flete por bulto de {nombre} no es un número.") from error
    if flete < 0 or flete > 10_000_000:
        raise ValueError(f"El flete por bulto de {nombre} no es válido.")
    alias = datos.get("alias") or []
    if isinstance(alias, str):
        alias = alias.split(",")
    return {
        "proveedor": nombre[:80],
        "alias": [a.strip()[:80] for a in alias if str(a).strip()][:10],
        "ciudad": str(datos.get("ciudad") or "").strip()[:80],
        "hora_corte": hora_valida(datos.get("hora_corte")),
        "plazo": plazo,
        "texto_cliente": str(datos.get("texto_cliente") or "").strip()[:80],
        "flete_bulto": round(flete, 2),
        "notas": str(datos.get("notas") or "").strip()[:500],
    }


def limpiar_config(datos: dict) -> dict:
    proveedores = [limpiar_proveedor(p) for p in (datos.get("proveedores") or [])]
    vistos = set()
    for p in proveedores:
        clave = normalizar(p["proveedor"])
        if clave in vistos:
            raise ValueError(f"El proveedor {p['proveedor']} está repetido.")
        vistos.add(clave)
    feriados = []
    for fecha in datos.get("feriados_extra") or []:
        fecha = str(fecha).strip()
        if not fecha:
            continue
        if not _FECHA.match(fecha):
            raise ValueError(f"La fecha '{fecha}' no es válida (usá AAAA-MM-DD).")
        feriados.append(fecha)
    return {"proveedores": proveedores, "feriados_extra": sorted(set(feriados))[:60]}


def obtener_config(database) -> dict:
    """Config guardada o, si no hay, la de por defecto (sin escribir en la base)."""
    documento = None
    try:
        documento = database.configuracion.find_one({"_id": ID_LOGISTICA})
    except Exception:
        documento = None
    if not documento or not isinstance(documento.get("proveedores"), list):
        config = copy.deepcopy(CONFIG_POR_DEFECTO)
        config["guardada"] = False
        return config
    return {
        "proveedores": documento.get("proveedores") or [],
        "feriados_extra": documento.get("feriados_extra") or [],
        "guardada": True,
        "actualizado_en": documento.get("actualizado_en"),
    }


def buscar_proveedor(config: dict, nombre_proveedor) -> dict | None:
    """Config de logística del proveedor de un producto (por nombre o alias)."""
    buscado = normalizar(nombre_proveedor)
    if not buscado:
        return None
    candidatos = []
    for entrada in config.get("proveedores") or []:
        nombres = [entrada.get("proveedor")] + list(entrada.get("alias") or [])
        for nombre in nombres:
            clave = normalizar(nombre)
            if not clave:
                continue
            if clave == buscado:
                return entrada
            if len(clave) >= 4 and re.search(r"\b" + re.escape(clave) + r"\b", buscado):
                candidatos.append((len(clave), entrada))
    if candidatos:
        return max(candidatos, key=lambda c: c[0])[1]
    return None


def feriados(config: dict) -> list[str]:
    return sorted(set(FERIADOS_NACIONALES) | set(config.get("feriados_extra") or []))


def entrega_producto(producto: dict, config: dict, cantidad: int | None = None) -> dict | None:
    """Plazo de entrega de un producto para la tienda (sin datos internos).

    - Con stock propio suficiente: entrega inmediata.
    - Si no, el plazo del producto (``plazo_entrega``) o el de su proveedor.
    - Sin proveedor configurado ni stock: ``None`` (se coordina por WhatsApp).
    """
    try:
        stock = float(producto.get("stock") or 0)
    except (TypeError, ValueError):
        stock = 0
    necesita = cantidad if isinstance(cantidad, int) and cantidad > 0 else 1
    if stock >= necesita:
        return {"plazo": "inmediato", "hora_corte": "", "texto": "", "inmediata": True, "origen": "stock"}

    proveedor = buscar_proveedor(config, producto.get("proveedor"))
    override = str(producto.get("plazo_entrega") or "").strip()
    if override in PLAZOS:
        plazo = override
    elif proveedor:
        plazo = proveedor.get("plazo")
    else:
        return None
    if plazo not in PLAZOS:
        return None
    if plazo == "inmediato":
        return {"plazo": "inmediato", "hora_corte": "", "texto": "", "inmediata": True, "origen": "proveedor"}
    return {
        "plazo": plazo,
        "hora_corte": (proveedor or {}).get("hora_corte", "") or "",
        "texto": (proveedor or {}).get("texto_cliente", "") or "",
        "inmediata": False,
        "origen": "proveedor",
    }


def agregar_entrega(items: list[dict], config: dict, con_proveedor: bool = False) -> list[dict]:
    """Suma ``entrega`` a cada producto de la tienda (los de solo consulta no).

    Con ``con_proveedor`` (ficha del producto) también suma ``entrega_si_falta``:
    el plazo del proveedor para cuando piden más unidades que el stock propio.
    """
    for item in items:
        if not isinstance(item, dict):
            continue
        override = item.pop("plazo_entrega", None)
        if item.get("solo_consulta") or item.get("venta_habilitada") is False:
            continue
        entrega = entrega_producto({**item, "plazo_entrega": override}, config)
        if entrega:
            item["entrega"] = entrega
            if con_proveedor and entrega.get("origen") == "stock":
                sin_stock = entrega_producto({**item, "stock": 0, "plazo_entrega": override}, config)
                if sin_stock:
                    item["entrega_si_falta"] = sin_stock
    return items


def flete_por_proveedor(config: dict, nombre_proveedor) -> float | None:
    """Flete por bulto (interno) del proveedor, para la gestión."""
    entrada = buscar_proveedor(config, nombre_proveedor)
    if not entrada:
        return None
    try:
        return float(entrada.get("flete_bulto") or 0)
    except (TypeError, ValueError):
        return None
