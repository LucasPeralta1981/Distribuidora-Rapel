import io
import math
import re
import unicodedata

import pandas as pd
from pydantic import ValidationError

from database.mongodb import db
from models.producto import Producto


MAXIMO_BYTES_ARCHIVO = 4 * 1024 * 1024
MAXIMO_FILAS = 2000
COLUMNAS_REQUERIDAS = {"codigo", "nombre", "categoria", "precio", "stock"}
ALIAS_COLUMNAS = {
    "codigo_producto": "codigo",
    "codigo_articulo": "codigo",
    "codigo_interno": "codigo",
    "nombre_producto": "nombre",
    "nombre_articulo": "nombre",
    "descripcion_producto": "descripcion",
    "precio_venta": "precio",
    "precio_final": "precio",
    "precio_b2b": "precio_mayorista",
    "precio_venta_mayorista": "precio_mayorista",
    "precio_mayorista_por_unidad": "precio_mayorista",
    "existencia": "stock",
    "cantidad_disponible": "stock",
    "stock_actual": "stock",
    "precio_de_lista": "precio_lista",
    "precio_de_oferta": "precio_oferta",
    "imagen_url": "imagen",
    "proveedor_nombre": "proveedor",
    "venta_a_pedido": "a_pedido",
    "sin_limite_de_stock": "a_pedido",
    "venta": "venta_habilitada",
    "habilitado_venta": "venta_habilitada",
    "disponible_para_venta": "venta_habilitada",
}


def _normalizar_columna(valor):
    texto = unicodedata.normalize("NFKD", str(valor).strip().lower())
    texto = "".join(letra for letra in texto if not unicodedata.combining(letra))
    texto = re.sub(r"[^a-z0-9]+", "_", texto).strip("_")
    return ALIAS_COLUMNAS.get(texto, texto)


def _vacio(valor):
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    try:
        return bool(pd.isna(valor))
    except (TypeError, ValueError):
        return False


def _texto(valor, predeterminado=""):
    if _vacio(valor):
        return predeterminado
    if isinstance(valor, float) and math.isfinite(valor) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def _numero(valor, nombre):
    if _vacio(valor):
        raise ValueError(f"Falta el valor de {nombre}.")

    texto = _texto(valor).replace("$", "").replace(" ", "")
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")

    try:
        resultado = float(texto)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{nombre.capitalize()} debe ser un número.") from error

    if not math.isfinite(resultado):
        raise ValueError(f"{nombre.capitalize()} debe ser un número válido.")
    return resultado


def _entero(valor, nombre, predeterminado=None, minimo=0):
    if _vacio(valor) and predeterminado is not None:
        return predeterminado
    numero = _numero(valor, nombre)
    if not numero.is_integer():
        raise ValueError(f"{nombre.capitalize()} debe ser un número entero.")
    resultado = int(numero)
    if resultado < minimo:
        raise ValueError(f"{nombre.capitalize()} debe ser como mínimo {minimo}.")
    return resultado


def _booleano(valor, nombre, predeterminado=False):
    if _vacio(valor):
        return predeterminado
    if isinstance(valor, bool):
        return valor
    texto = _texto(valor).lower()
    if texto in {"si", "sí", "true", "1", "verdadero", "yes"}:
        return True
    if texto in {"no", "false", "0", "falso"}:
        return False
    raise ValueError(f"{nombre.capitalize()} debe ser sí/no o verdadero/falso.")


def _leer_archivo(contenido, nombre_archivo):
    extension = nombre_archivo.lower().rsplit(".", 1)[-1] if "." in nombre_archivo else ""
    archivo = io.BytesIO(contenido)

    if extension == "csv":
        try:
            return pd.read_csv(archivo, sep=None, engine="python", dtype=object)
        except UnicodeDecodeError:
            archivo.seek(0)
            return pd.read_csv(
                archivo,
                sep=None,
                engine="python",
                dtype=object,
                encoding="latin-1",
            )
    if extension == "xlsx":
        return pd.read_excel(archivo, dtype=object)
    raise ValueError("Usá un archivo CSV o Excel .xlsx.")


def previsualizar_productos_excel(contenido, nombre_archivo):
    if not contenido:
        return {"total_filas": 0, "productos": [], "errores": [{"fila": None, "mensaje": "El archivo está vacío."}]}
    if len(contenido) > MAXIMO_BYTES_ARCHIVO:
        return {"total_filas": 0, "productos": [], "errores": [{"fila": None, "mensaje": "El archivo supera el límite de 4 MB."}]}

    try:
        tabla = _leer_archivo(contenido, nombre_archivo)
    except (ValueError, UnicodeDecodeError, pd.errors.ParserError, ImportError) as error:
        return {"total_filas": 0, "productos": [], "errores": [{"fila": None, "mensaje": str(error) or "No se pudo leer el archivo."}]}
    except Exception:
        return {"total_filas": 0, "productos": [], "errores": [{"fila": None, "mensaje": "No se pudo leer el archivo. Revisá que sea un CSV o Excel válido."}]}

    columnas = [_normalizar_columna(columna) for columna in tabla.columns]
    duplicadas = sorted({columna for columna in columnas if columnas.count(columna) > 1 and columna})
    if duplicadas:
        return {
            "total_filas": 0,
            "productos": [],
            "errores": [{"fila": 1, "mensaje": "Hay columnas repetidas: " + ", ".join(duplicadas) + "."}],
        }
    tabla.columns = columnas

    faltantes = sorted(COLUMNAS_REQUERIDAS - set(columnas))
    if faltantes:
        return {
            "total_filas": 0,
            "productos": [],
            "errores": [{"fila": 1, "mensaje": "Faltan columnas obligatorias: " + ", ".join(faltantes) + "."}],
        }

    tabla = tabla.loc[~tabla.apply(lambda fila: all(_vacio(valor) for valor in fila), axis=1)]
    total_filas = len(tabla)
    if total_filas == 0:
        return {"total_filas": 0, "productos": [], "errores": [{"fila": None, "mensaje": "El archivo no contiene productos."}]}
    if total_filas > MAXIMO_FILAS:
        return {
            "total_filas": total_filas,
            "productos": [],
            "errores": [{"fila": None, "mensaje": f"El archivo supera el máximo de {MAXIMO_FILAS} productos por carga."}],
        }

    productos = []
    errores = []
    codigos_vistos = set()
    skus_vistos = set()

    for indice, fila in tabla.iterrows():
        numero_fila = int(indice) + 2 if isinstance(indice, (int, float)) else len(productos) + len(errores) + 2
        valores = fila.to_dict()
        codigo = _texto(valores.get("codigo"))
        sku = _texto(valores.get("sku"), codigo.upper())
        codigo_clave = codigo.casefold()
        sku_clave = sku.casefold()

        if codigo and codigo_clave in codigos_vistos:
            errores.append({"fila": numero_fila, "mensaje": f"El código {codigo} está repetido dentro del archivo."})
            continue
        if sku and sku_clave in skus_vistos:
            errores.append({"fila": numero_fila, "mensaje": f"El SKU {sku} está repetido dentro del archivo."})
            continue

        try:
            if not codigo:
                raise ValueError("Falta el código del producto.")
            if not _texto(valores.get("nombre")):
                raise ValueError("Falta el nombre del producto.")
            if not _texto(valores.get("categoria")):
                raise ValueError("Falta la categoría.")

            producto = Producto(
                codigo=codigo,
                sku=sku,
                nombre=_texto(valores.get("nombre")),
                marca=_texto(valores.get("marca")),
                proveedor=_texto(valores.get("proveedor")),
                categoria=_texto(valores.get("categoria")),
                descripcion=_texto(valores.get("descripcion")),
                precio=_numero(valores.get("precio"), "precio"),
                precio_mayorista=_numero(valores.get("precio_mayorista"), "precio mayorista") if not _vacio(valores.get("precio_mayorista")) else None,
                precio_lista=_numero(valores.get("precio_lista"), "precio de lista") if not _vacio(valores.get("precio_lista")) else 0,
                precio_oferta=_numero(valores.get("precio_oferta"), "precio de oferta") if not _vacio(valores.get("precio_oferta")) else 0,
                stock=_entero(valores.get("stock"), "stock"),
                stock_minimo=_entero(valores.get("stock_minimo"), "stock mínimo", predeterminado=0),
                imagen=_texto(valores.get("imagen")),
                destacado=_booleano(valores.get("destacado"), "destacado"),
                activo=_booleano(valores.get("activo"), "activo", predeterminado=True),
                a_pedido=_booleano(valores.get("a_pedido"), "a pedido", predeterminado=False),
                venta_habilitada=_booleano(valores.get("venta_habilitada"), "venta habilitada", predeterminado=True),
                unidad_medida=_texto(valores.get("unidad_medida"), "UN").upper(),
                peso=_numero(valores.get("peso"), "peso") if not _vacio(valores.get("peso")) else 0,
                iva=_numero(valores.get("iva"), "IVA") if not _vacio(valores.get("iva")) else 21,
                venta_minima=_entero(valores.get("venta_minima"), "venta mínima", predeterminado=1, minimo=1),
                slug=_texto(valores.get("slug")),
            ).model_dump()
        except (ValueError, ValidationError) as error:
            if isinstance(error, ValidationError):
                mensaje = error.errors()[0].get("msg", "Revisá los datos de esta fila.")
            else:
                mensaje = str(error)
            errores.append({"fila": numero_fila, "mensaje": mensaje})
            continue

        codigos_vistos.add(codigo_clave)
        skus_vistos.add(sku_clave)
        productos.append({"fila": numero_fila, "producto": producto})

    codigos = [item["producto"]["codigo"] for item in productos]
    skus = [item["producto"]["sku"] for item in productos]
    existentes = []
    if codigos:
        existentes = list(
            db.productos.find(
                {"$or": [{"codigo": {"$in": codigos}}, {"sku": {"$in": skus}}]},
                {"codigo": 1, "sku": 1},
            )
        )

    codigos_existentes = {str(item.get("codigo", "")).casefold() for item in existentes}
    skus_existentes = {str(item.get("sku", "")).casefold() for item in existentes}
    productos_nuevos = []
    for item in productos:
        producto = item["producto"]
        codigo_repetido = producto["codigo"].casefold() in codigos_existentes
        sku_repetido = producto["sku"].casefold() in skus_existentes
        if codigo_repetido or sku_repetido:
            repetidos = []
            if codigo_repetido:
                repetidos.append(f"el código {producto['codigo']}")
            if sku_repetido:
                repetidos.append(f"el SKU {producto['sku']}")
            errores.append({"fila": item["fila"], "mensaje": "Ya existe " + " y ".join(repetidos) + " en el catálogo."})
        else:
            productos_nuevos.append(item)

    return {"total_filas": total_filas, "productos": productos_nuevos, "errores": errores}


def importar_productos_excel(contenido, nombre_archivo):
    resultado = previsualizar_productos_excel(contenido, nombre_archivo)
    if resultado["errores"]:
        return {**resultado, "productos_importados": 0}

    documentos = [item["producto"] for item in resultado["productos"]]
    if documentos:
        db.productos.insert_many(documentos, ordered=True)
    return {**resultado, "productos_importados": len(documentos)}
