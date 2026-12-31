"""Listado paginado del catálogo (tienda y panel).

Todo se resuelve en Mongo: filtro, orden, página y conteos (facetas), así la
tienda no descarga el catálogo entero (con ~25.000 artículos eran ~18 MB).

- Búsqueda: cada palabra tiene que aparecer (en cualquier orden) en código,
  SKU, nombre, marca, modelo o descripción. Sin distinguir mayúsculas ni
  acentos ("bateria" encuentra "Batería").
- Los artículos de solo consulta (aceites, neumáticos...) siguen sin mostrar
  precio: cada ítem pasa por ``producto_para_usuario``. Además, en la tienda
  el filtro por precio los excluye y el orden por precio los manda al final,
  para no revelar su precio por el orden.
"""

import math
import re
import unicodedata

from services.precio_service import productos_para_usuario

LIMITE_POR_DEFECTO = 24
LIMITE_MAXIMO = 100
MAXIMO_PALABRAS = 8
MAXIMO_TEXTO = 100
MAXIMO_FACETA = 300

CAMPOS_BUSQUEDA = ("codigo", "sku", "nombre", "marca", "modelo", "descripcion")

# Campos que necesita la tarjeta de la tienda (sin descripción ni datos internos).
PROYECCION_TIENDA = {
    campo: 1 for campo in (
        "codigo", "sku", "nombre", "marca", "proveedor", "categoria", "tipo", "imagen",
        "stock", "a_pedido", "venta_habilitada", "solo_consulta", "destacado",
        "precio", "precio_mayorista", "precio_lista", "precio_oferta",
        "unidad_medida", "venta_minima", "iva", "slug",
        # Plazo de entrega propio del producto (se convierte en ``entrega``).
        "plazo_entrega",
        # Internos (piso del precio mayorista); se quitan antes de responder.
        "precio_costo", "maestro_codigo",
    )
}

ORDENES = {
    "relevancia": [("destacado", -1), ("_id", 1)],
    "precio-asc": [("precio", 1), ("codigo", 1)],
    "precio-desc": [("precio", -1), ("codigo", 1)],
    "nombre": [("nombre", 1), ("codigo", 1)],
    "nombre-desc": [("nombre", -1), ("codigo", 1)],
    "nuevos": [("_id", -1)],
    "codigo": [("codigo", 1)],
}

CATEGORIAS_INVALIDAS = ["", None, "string"]

_VARIANTES = {
    "a": "aáàäâã", "e": "eéèëê", "i": "iíìïî", "o": "oóòöôõ",
    "u": "uúùüû", "n": "nñ", "c": "cç",
}


def normalizar(texto) -> str:
    """Minúsculas y sin acentos."""
    descompuesto = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).lower()


def patron_flexible(texto: str) -> str:
    """Regex que encuentra ``texto`` sin importar acentos ni mayúsculas."""
    partes = []
    for caracter in normalizar(texto):
        variantes = _VARIANTES.get(caracter)
        if variantes:
            partes.append("[" + variantes + variantes.upper() + "]")
        else:
            partes.append(re.escape(caracter))
    return "".join(partes)


_SEPARADORES = r"[\s\-/._]*"
_VISCOSIDAD = re.compile(r"\b(\d{1,2})\s*w\s*[-/._]?\s*(\d{1,3})\b")


def palabras_busqueda(texto) -> list[str]:
    limpio = str(texto or "").strip()[:MAXIMO_TEXTO]
    # "5w 30", "5W-30", "5w/30" -> "5w30" (una sola palabra)
    unido = _VISCOSIDAD.sub(r"\1w\2", normalizar(limpio))
    palabras = []
    for p in unido.split():
        p = p.strip("-/._")
        if p:
            palabras.append(p)
    return palabras[:MAXIMO_PALABRAS]


def patron_busqueda(palabra: str) -> str:
    """Como patron_flexible, pero si la palabra mezcla letras y números
    (5w30, 10w40, 6204zz, h4) tolera separadores entre caracteres, así
    "5w30" encuentra "5W-30", "5W 30" o "5W/30" en cualquier lista."""
    compacta = re.sub(r"[-/._]", "", palabra)
    if not (re.search(r"\d", compacta) and re.search(r"[a-z]", compacta)) and compacta == palabra:
        return patron_flexible(palabra)
    return _SEPARADORES.join(patron_flexible(c) for c in compacta)


# Muchos artículos de Impotools llegan sin marca: los códigos EMTOP empiezan
# con "E" + letra (misma regla que marcaVisible en el frontend).
FILTRO_EMTOP_INFERIDA = {
    "marca": {"$in": ["", None, "string"]},
    "proveedor": {"$regex": "^impotools$", "$options": "i"},
    "codigo": {"$regex": "^E[A-Z]"},
}


def _texto_exacto(valor: str) -> dict:
    return {"$regex": "^" + patron_flexible(valor.strip()) + "$", "$options": "i"}


def filtro_marca(marca: str) -> dict:
    condicion = {"marca": _texto_exacto(marca)}
    if normalizar(marca).strip() == "emtop":
        return {"$or": [condicion, FILTRO_EMTOP_INFERIDA]}
    return condicion


def filtro_busqueda(texto) -> list[dict]:
    condiciones = []
    for palabra in palabras_busqueda(texto):
        patron = patron_busqueda(palabra)
        opciones = [{campo: {"$regex": patron, "$options": "i"}} for campo in CAMPOS_BUSQUEDA]
        if len(palabra) >= 3 and palabra in "emtop":
            opciones.append(FILTRO_EMTOP_INFERIDA)
        condiciones.append({"$or": opciones})
    return condiciones


def _texto(valor) -> str:
    return str(valor or "").strip()[:MAXIMO_TEXTO]


def armar_filtro(parametros: dict, *, admin: bool = False, omitir: tuple = ()) -> dict:
    """Arma el filtro de Mongo. ``omitir`` deja afuera filtros (para facetas)."""
    condiciones: list[dict] = []

    estado = parametros.get("estado") or "activos"
    if not admin or estado == "activos":
        condiciones.append({"activo": True})
    elif estado == "inactivos":
        condiciones.append({"activo": {"$ne": True}})

    if not admin:
        condiciones.append({"categoria": {"$nin": CATEGORIAS_INVALIDAS}})

    categoria = _texto(parametros.get("categoria"))
    if categoria and "categoria" not in omitir:
        # Igualdad exacta (usa el índice); los valores salen de las facetas.
        condiciones.append({"categoria": categoria})

    subcategoria = _texto(parametros.get("subcategoria"))
    if subcategoria and "subcategoria" not in omitir:
        condiciones.append({"tipo": _texto_exacto(subcategoria)})

    marca = _texto(parametros.get("marca"))
    if marca and "marca" not in omitir:
        condiciones.append(filtro_marca(marca))

    proveedor = _texto(parametros.get("proveedor"))
    if proveedor and "proveedor" not in omitir:
        condiciones.append({"proveedor": _texto_exacto(proveedor)})

    condiciones.extend(filtro_busqueda(parametros.get("buscar")))

    if parametros.get("destacado"):
        condiciones.append({"destacado": True})
    if parametros.get("oferta"):
        condiciones.append({"precio_oferta": {"$gt": 0}})
    if parametros.get("a_pedido"):
        condiciones.append({"a_pedido": True})
    if parametros.get("disponible"):
        condiciones.append({"venta_habilitada": {"$ne": False}})
        condiciones.append({"solo_consulta": {"$ne": True}})
        condiciones.append({"$or": [{"stock": {"$gt": 0}}, {"a_pedido": True}]})

    venta = parametros.get("venta")
    if admin and venta == "habilitada":
        condiciones.append({"venta_habilitada": {"$ne": False}})
    elif admin and venta == "consulta":
        condiciones.append({"venta_habilitada": False})
    if admin and parametros.get("sin_sku"):
        condiciones.append({"sku": {"$in": ["", None]}})

    precio_min = parametros.get("precio_min")
    precio_max = parametros.get("precio_max")
    if precio_min is not None or precio_max is not None:
        rango = {}
        if precio_min is not None:
            rango["$gte"] = float(precio_min)
        if precio_max is not None:
            rango["$lte"] = float(precio_max)
        condiciones.append({"precio": rango})
        if not admin:
            # El precio de los artículos de solo consulta no es público.
            condiciones.append({"venta_habilitada": {"$ne": False}})

    if not condiciones:
        return {}
    if len(condiciones) == 1:
        return condiciones[0]
    return {"$and": condiciones}


def _y(filtro: dict, extra: dict) -> dict:
    if not filtro:
        return extra
    return {"$and": [filtro, extra]}


def _pagina(coleccion, filtro, orden, saltar, limite, proyeccion):
    if limite <= 0:
        return []
    cursor = coleccion.find(filtro, proyeccion) if proyeccion else coleccion.find(filtro)
    return list(cursor.sort(orden).skip(saltar).limit(limite))


def buscar_pagina(coleccion, filtro, orden_nombre, pagina, limite, *, admin=False, proyeccion=None):
    """Devuelve (documentos, total) de la página pedida."""
    total = coleccion.count_documents(filtro)
    saltar = (pagina - 1) * limite
    orden = ORDENES.get(orden_nombre, ORDENES["relevancia"])

    if orden_nombre in ("precio-asc", "precio-desc") and not admin:
        # Primero los que tienen precio público; los de solo consulta al final
        # (sin revelar su precio por el orden).
        filtro_venta = _y(filtro, {"venta_habilitada": {"$ne": False}})
        filtro_consulta = _y(filtro, {"venta_habilitada": False})
        con_precio = coleccion.count_documents(filtro_venta)
        documentos = []
        if saltar < con_precio:
            documentos = _pagina(coleccion, filtro_venta, orden, saltar, limite, proyeccion)
        restantes = limite - len(documentos)
        if restantes > 0:
            documentos += _pagina(
                coleccion, filtro_consulta, ORDENES["nombre"],
                max(0, saltar - con_precio), restantes, proyeccion,
            )
        return documentos, total

    return _pagina(coleccion, filtro, orden, saltar, limite, proyeccion), total


def contar_por(coleccion, filtro, campo, tope=MAXIMO_FACETA) -> list[dict]:
    """Cantidad de artículos por valor de ``campo`` (sin distinguir mayúsculas/acentos)."""
    pipeline = [
        {"$match": filtro or {}},
        {"$group": {"_id": f"${campo}", "cantidad": {"$sum": 1}}},
    ]
    grupos: dict[str, dict] = {}
    for fila in coleccion.aggregate(pipeline):
        valor = str(fila.get("_id") or "").strip()
        if not valor or valor.lower() == "string":
            continue
        clave = normalizar(valor)
        actual = grupos.get(clave)
        if actual is None:
            grupos[clave] = {"valor": valor, "cantidad": fila["cantidad"], "_mayor": fila["cantidad"]}
        else:
            actual["cantidad"] += fila["cantidad"]
            if fila["cantidad"] > actual["_mayor"]:
                actual["valor"], actual["_mayor"] = valor, fila["cantidad"]
    resultado = sorted(grupos.values(), key=lambda g: -g["cantidad"])[:tope]
    for g in resultado:
        g.pop("_mayor", None)
    return sorted(resultado, key=lambda g: normalizar(g["valor"]))


def contar_marcas(coleccion, filtro) -> list[dict]:
    marcas = contar_por(coleccion, filtro, "marca")
    inferidas = coleccion.count_documents(_y(filtro, FILTRO_EMTOP_INFERIDA))
    if inferidas:
        existente = next((m for m in marcas if normalizar(m["valor"]) == "emtop"), None)
        if existente:
            existente["cantidad"] += inferidas
        else:
            marcas.append({"valor": "EMTOP", "cantidad": inferidas})
            marcas.sort(key=lambda g: normalizar(g["valor"]))
    return marcas


def facetas(coleccion, parametros: dict, *, admin=False) -> dict:
    """Conteos para los filtros, con el resto de los filtros aplicados.

    Categorías ignoran categoría/subcategoría/marca (para poder cambiar de
    rubro); marcas ignoran la marca elegida; subcategorías sólo con un rubro.
    """
    resultado = {
        "categorias": contar_por(
            coleccion, armar_filtro(parametros, admin=admin, omitir=("categoria", "subcategoria", "marca")), "categoria"
        ),
        "marcas": contar_marcas(coleccion, armar_filtro(parametros, admin=admin, omitir=("marca",))),
        "subcategorias": [],
    }
    if _texto(parametros.get("categoria")):
        resultado["subcategorias"] = contar_por(
            coleccion, armar_filtro(parametros, admin=admin, omitir=("subcategoria", "marca")), "tipo"
        )
    if admin:
        resultado["proveedores"] = contar_por(
            coleccion, armar_filtro(parametros, admin=admin, omitir=("proveedor",)), "proveedor"
        )
    return resultado


def listar(coleccion, parametros: dict, usuario=None, *, admin=False) -> dict:
    pagina = max(1, int(parametros.get("pagina") or 1))
    limite = min(LIMITE_MAXIMO, max(1, int(parametros.get("limite") or LIMITE_POR_DEFECTO)))
    orden = parametros.get("orden") if parametros.get("orden") in ORDENES else "relevancia"

    filtro = armar_filtro(parametros, admin=admin)
    documentos, total = buscar_pagina(
        coleccion, filtro, orden, pagina, limite,
        admin=admin, proyeccion=None if admin else PROYECCION_TIENDA,
    )
    respuesta = {
        "items": productos_para_usuario(documentos, usuario),
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "paginas": max(1, math.ceil(total / limite)) if total else 0,
        "hay_mas": pagina * limite < total,
        "orden": orden,
    }
    if parametros.get("facetas", True):
        respuesta["facetas"] = facetas(coleccion, parametros, admin=admin)
    return respuesta


# ---------------------------------------------------------------------------
# Sugerencias para autocompletar (buscadores del panel)
# ---------------------------------------------------------------------------
# Más liviano que ``listar``: sin conteos ni facetas, pocos campos y con los
# códigos exactos primero (lo que se tipea en una nota de pedido suele ser el
# código o el SKU).

MAXIMO_SUGERENCIAS = 20

PROYECCION_SUGERENCIA = {
    campo: 1 for campo in (
        "codigo", "sku", "nombre", "marca", "modelo", "proveedor", "categoria", "tipo",
        "imagen", "stock", "a_pedido", "venta_habilitada", "solo_consulta", "activo", "descripcion",
        "precio", "precio_mayorista", "precio_base", "coeficiente", "iva",
    )
}


def puntaje_sugerencia(producto: dict, texto: str) -> int:
    """Menor es mejor: código/SKU exacto, código que empieza igual, nombre que
    empieza igual, palabra que empieza igual y, al final, el resto."""
    termino = normalizar(texto).strip()
    if not termino:
        return 9
    codigos = [normalizar(producto.get(c)).strip() for c in ("codigo", "sku")]
    if termino in codigos:
        return 0
    if any(c.startswith(termino) for c in codigos if c):
        return 1
    nombre = normalizar(producto.get("nombre"))
    if nombre.startswith(termino):
        return 2
    primera = termino.split()[0]
    if any(p.startswith(primera) for p in nombre.split()):
        return 3
    if normalizar(producto.get("marca")).startswith(primera) or normalizar(producto.get("modelo")).startswith(primera):
        return 4
    return 5


def sugerencias(coleccion, texto, limite=10, *, admin=False, estado="activos", usuario=None) -> dict:
    texto = _texto(texto)
    limite = min(MAXIMO_SUGERENCIAS, max(1, int(limite or 10)))
    if len(texto) < 2:
        return {"items": [], "texto": texto}
    base = armar_filtro({"estado": estado}, admin=admin)
    proyeccion = PROYECCION_SUGERENCIA if admin else PROYECCION_TIENDA

    vistos, documentos = set(), []

    def sumar(cursor):
        for doc in cursor:
            clave = str(doc.get("_id") or doc.get("codigo"))
            if clave not in vistos:
                vistos.add(clave)
                documentos.append(doc)

    # 1) Código o SKU exacto (sin distinguir mayúsculas ni acentos).
    exacto = {"$or": [{"codigo": _texto_exacto(texto)}, {"sku": _texto_exacto(texto)}]}
    sumar(coleccion.find(_y(base, exacto), proyeccion).limit(limite))
    # 2) Todas las palabras en código, SKU, nombre, marca, modelo o descripción.
    filtro = armar_filtro({"estado": estado, "buscar": texto}, admin=admin)
    sumar(coleccion.find(filtro, proyeccion).sort(ORDENES["nombre"]).limit(limite * 4))

    documentos.sort(key=lambda d: (puntaje_sugerencia(d, texto), normalizar(d.get("nombre"))))
    return {
        "items": productos_para_usuario(documentos[:limite], usuario),
        "texto": texto,
    }
