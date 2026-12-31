import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from database.mongodb import db
from models.producto import Producto
from services.margen_service import (
    REDONDEO_POR_DEFECTO,
    calcular_cambio,
    coeficiente_desde_porcentaje,
    filtro_masivo,
    validar_coeficiente,
)
from services import auditoria_service, catalogo_service, entrega_service
from services.precio_service import producto_para_usuario, productos_para_usuario
from services.security_service import obtener_usuario_opcional, verificar_admin

router = APIRouter(
    prefix="/productos",
    tags=["Productos"]
)


class PrecioMayoristaActualizado(BaseModel):
    precio_mayorista: float | None = Field(default=None, ge=0)


class EdicionProducto(BaseModel):
    """Edición parcial desde el panel: sólo se guardan los campos enviados.

    El precio no se edita acá: se cambia con PATCH /productos/{codigo}/precio
    (base × coeficiente) para no perder el margen.
    """
    nombre: str | None = Field(default=None, min_length=1, max_length=200)
    sku: str | None = Field(default=None, max_length=80)
    marca: str | None = Field(default=None, max_length=80)
    proveedor: str | None = Field(default=None, max_length=80)
    categoria: str | None = Field(default=None, min_length=1, max_length=80)
    tipo: str | None = Field(default=None, max_length=80)
    modelo: str | None = Field(default=None, max_length=120)
    descripcion: str | None = Field(default=None, max_length=4000)
    stock: int | None = Field(default=None, ge=0)
    imagen: str | None = Field(default=None, max_length=1000)
    destacado: bool | None = None
    a_pedido: bool | None = None
    venta_habilitada: bool | None = None
    precio_mayorista: float | None = Field(default=None, ge=0)
    unidad_medida: str | None = Field(default=None, max_length=20)
    iva: float | None = Field(default=None, ge=0, le=100)
    venta_minima: int | None = Field(default=None, gt=0)
    # Plazo de entrega propio del producto ("" = el de su proveedor). Ej.: un
    # lubricante de Castelli que está en Tandil -> "inmediato".
    plazo_entrega: Literal["", "inmediato", "mismo_dia", "dia_siguiente"] | None = None


class DisponibleTienda(BaseModel):
    """Interruptor "Disponible en la tienda" de un producto (campo ``activo``)."""
    disponible: bool
    motivo: str | None = Field(default=None, max_length=500)


def _con_entrega(items, con_proveedor: bool = False):
    """Suma el plazo de entrega (sin datos internos) a productos de la tienda."""
    lista = list(items)
    try:
        config = entrega_service.obtener_config(db)
    except Exception:
        return lista
    return entrega_service.agregar_entrega(lista, config, con_proveedor=con_proveedor)


class CambioPrecio(BaseModel):
    precio_base: float | None = Field(default=None, ge=0)
    coeficiente: float | None = None
    porcentaje: float | None = None
    redondeo: str = REDONDEO_POR_DEFECTO
    dry_run: bool = False


class CambioPrecioMasivo(BaseModel):
    categoria: str | None = None
    rubro: str | None = None  # sinónimo de categoría
    marca: str | None = None
    tipo: str | None = None
    proveedor: str | None = None
    # Etapa 2: productos con oferta activa de este proveedor (id de la colección proveedores).
    proveedor_id: str | None = None
    texto: str | None = None
    codigos: list[str] | None = None
    coeficiente: float | None = None
    porcentaje: float | None = None
    redondeo: str = REDONDEO_POR_DEFECTO
    dry_run: bool = True


MAXIMO_VISTA_PREVIA = 200


class CambioEstadoMasivo(BaseModel):
    """Habilitar/deshabilitar la venta o mostrar/ocultar en la tienda por filtro."""
    categoria: str | None = Field(default=None, max_length=120)
    # Rubro = subcategoría (en la base se guarda en ``tipo``; ej.: FRENOS en Repuestos).
    rubro: str | None = Field(default=None, max_length=120)
    subcategoria: str | None = Field(default=None, max_length=120)
    tipo: str | None = Field(default=None, max_length=120)
    marca: str | None = Field(default=None, max_length=120)
    proveedor: str | None = Field(default=None, max_length=120)
    texto: str | None = Field(default=None, max_length=200)
    codigos: list[str] | None = Field(default=None, max_length=5000)
    # Mismos filtros extra que la tabla del panel (venta habilitada / solo consulta, sin SKU).
    venta: Literal["habilitada", "consulta"] | None = None
    sin_sku: bool = False
    accion: Literal["habilitar_venta", "solo_consulta", "mostrar", "ocultar"]
    # Para habilitar/solo consulta: sobre qué productos (mostrar = inactivos, ocultar = activos).
    estado: Literal["activos", "inactivos", "todos"] = "activos"
    motivo: str | None = Field(default=None, max_length=500)
    dry_run: bool = True


# Aceites (Lubricantes) y neumáticos nunca se venden por carrito: el cambio
# masivo los saltea al habilitar la venta (se pueden ocultar o pasar a consulta).
CATEGORIAS_SIEMPRE_CONSULTA = ("Lubricantes", "Aceites", "Neumáticos", "Neumaticos")
MAXIMO_MUESTRA_ESTADO = 50
MOTIVO_MINIMO = 5
_ACCIONES_ESTADO = {
    "habilitar_venta": "Habilitar para la venta",
    "solo_consulta": "Pasar a sólo consulta",
    "mostrar": "Mostrar en la tienda",
    "ocultar": "Ocultar de la tienda",
}


def _coeficiente_pedido(coeficiente, porcentaje, obligatorio: bool):
    if coeficiente is not None and porcentaje is not None:
        raise HTTPException(status_code=400, detail="Mandá coeficiente o porcentaje, no los dos.")
    if coeficiente is not None:
        return validar_coeficiente(coeficiente)
    if porcentaje is not None:
        return coeficiente_desde_porcentaje(porcentaje)
    if obligatorio:
        raise HTTPException(status_code=400, detail="Indicá un coeficiente (ej.: 1.25) o un porcentaje (ej.: 25).")
    return None

# =====================================
# LISTAR PRODUCTOS ACTIVOS
# =====================================

@router.get("/")
def listar_productos(
    usuario: dict | None = Depends(obtener_usuario_opcional)
):
    return _con_entrega(productos_para_usuario(db.productos.find({"activo": True}), usuario))


# =====================================
# LISTADO PAGINADO (TIENDA)
# =====================================
# GET /productos/ (sin paginar) queda por compatibilidad; la tienda usa este.

def _parametros_listado(**valores) -> dict:
    return {clave: valor for clave, valor in valores.items() if valor not in (None, "")}


@router.get("/listado")
def listado_productos(
    pagina: int = Query(default=1, ge=1, le=10000),
    limite: int = Query(default=catalogo_service.LIMITE_POR_DEFECTO, ge=1, le=catalogo_service.LIMITE_MAXIMO),
    buscar: str | None = Query(default=None, max_length=200),
    categoria: str | None = Query(default=None, max_length=120),
    subcategoria: str | None = Query(default=None, max_length=120),
    marca: str | None = Query(default=None, max_length=120),
    proveedor: str | None = Query(default=None, max_length=120),
    destacado: bool = False,
    oferta: bool = False,
    a_pedido: bool = False,
    disponible: bool = False,
    precio_min: float | None = Query(default=None, ge=0),
    precio_max: float | None = Query(default=None, ge=0),
    orden: str = Query(default="relevancia", max_length=20),
    facetas: bool = True,
    usuario: dict | None = Depends(obtener_usuario_opcional)
):
    """Una página del catálogo con filtros, orden, total y conteos por filtro."""
    parametros = _parametros_listado(
        pagina=pagina, limite=limite, buscar=buscar, categoria=categoria,
        subcategoria=subcategoria, marca=marca, proveedor=proveedor, destacado=destacado,
        oferta=oferta, a_pedido=a_pedido, disponible=disponible, precio_min=precio_min,
        precio_max=precio_max, orden=orden,
    )
    parametros["facetas"] = facetas
    respuesta = catalogo_service.listar(db.productos, parametros, usuario)
    respuesta["items"] = _con_entrega(respuesta.get("items") or [])
    return respuesta


# =====================================
# LISTADO PAGINADO (PANEL)
# =====================================

@router.get("/admin/listado")
def listado_productos_admin(
    pagina: int = Query(default=1, ge=1, le=10000),
    limite: int = Query(default=50, ge=1, le=catalogo_service.LIMITE_MAXIMO),
    buscar: str | None = Query(default=None, max_length=200),
    categoria: str | None = Query(default=None, max_length=120),
    subcategoria: str | None = Query(default=None, max_length=120),
    marca: str | None = Query(default=None, max_length=120),
    proveedor: str | None = Query(default=None, max_length=120),
    estado: str = Query(default="activos", pattern="^(activos|inactivos|todos)$"),
    venta: str | None = Query(default=None, pattern="^(habilitada|consulta)$"),
    sin_sku: bool = False,
    destacado: bool = False,
    oferta: bool = False,
    a_pedido: bool = False,
    orden: str = Query(default="codigo", max_length=20),
    facetas: bool = True,
    usuario: dict = Depends(verificar_admin)
):
    """Listado del panel: incluye base, coeficiente e inactivos (con ``estado``)."""
    parametros = _parametros_listado(
        pagina=pagina, limite=limite, buscar=buscar, categoria=categoria,
        subcategoria=subcategoria, marca=marca, proveedor=proveedor, estado=estado,
        venta=venta, sin_sku=sin_sku, destacado=destacado, oferta=oferta,
        a_pedido=a_pedido, orden=orden,
    )
    parametros["facetas"] = facetas
    respuesta = catalogo_service.listar(db.productos, parametros, usuario, admin=True)
    respuesta["sin_sku"] = db.productos.count_documents(
        catalogo_service.armar_filtro({"estado": estado, "sin_sku": True}, admin=True)
    )
    respuesta["total_catalogo"] = db.productos.count_documents(
        catalogo_service.armar_filtro({"estado": estado}, admin=True)
    )
    return respuesta


@router.get("/admin/sugerencias")
def sugerencias_productos_admin(
    q: str = Query(default="", max_length=200),
    limite: int = Query(default=10, ge=1, le=catalogo_service.MAXIMO_SUGERENCIAS),
    estado: str = Query(default="activos", pattern="^(activos|inactivos|todos)$"),
    usuario: dict = Depends(verificar_admin)
):
    """Autocompletar del panel: pocos campos, sin conteos, código exacto primero.
    El frontend usa ``/admin/listado`` si este todavía no está publicado."""
    return catalogo_service.sugerencias(db.productos, q, limite, admin=True, estado=estado, usuario=usuario)


@router.get("/admin/opciones")
def opciones_productos_admin(
    categoria: str | None = Query(default=None, max_length=120),
    estado: str = Query(default="activos", pattern="^(activos|inactivos|todos)$"),
    solo: str | None = Query(default=None, pattern="^rubros$"),
    _: dict = Depends(verificar_admin)
):
    """Valores para los selectores del panel (rubros, marcas, proveedores, tipos)
    sin descargar el catálogo.

    - ``categorias``/``marcas``/``proveedores``/``tipos``: listas de textos (como antes).
    - ``conteos.categorias``: cada categoría con su cantidad.
    - ``rubros``: con ``categoria``, sus rubros/subcategorías (campo ``tipo``) con
      cantidad, ej. Repuestos → FRENOS (3.876). ``solo=rubros`` devuelve sólo eso.
    """
    base = catalogo_service.armar_filtro({"estado": estado}, admin=True)
    rubros = []
    if categoria and categoria.strip():
        rubros = catalogo_service.contar_por(
            db.productos, catalogo_service.armar_filtro({"estado": estado, "categoria": categoria}, admin=True), "tipo"
        )
    if solo == "rubros":
        return {"categoria": (categoria or "").strip(), "rubros": rubros}
    conteo_categorias = catalogo_service.contar_por(db.productos, base, "categoria")
    respuesta = {"categorias": [g["valor"] for g in conteo_categorias]}
    for campo, origen in (("marcas", "marca"), ("proveedores", "proveedor"), ("tipos", "tipo")):
        respuesta[campo] = [g["valor"] for g in catalogo_service.contar_por(db.productos, base, origen)]
    respuesta["conteos"] = {"categorias": conteo_categorias}
    respuesta["rubros"] = rubros
    return respuesta


# =====================================
# PRODUCTOS DESTACADOS
# =====================================

@router.get("/destacados")
def productos_destacados(
    limite: int | None = Query(default=None, ge=1, le=catalogo_service.LIMITE_MAXIMO),
    usuario: dict | None = Depends(obtener_usuario_opcional)
):
    cursor = db.productos.find(
        {"activo": True, "destacado": True}, catalogo_service.PROYECCION_TIENDA
    ).sort([("_id", 1)])
    if limite:
        cursor = cursor.limit(limite)
    return _con_entrega(productos_para_usuario(cursor, usuario))


# =====================================
# LISTAR MARCAS
# =====================================

@router.get("/marcas")
def listar_marcas():

    marcas = db.productos.distinct(
        "marca"
    )

    marcas.sort()

    return marcas


# =====================================
# BUSCAR PRODUCTOS
# =====================================

@router.get("/buscar/{texto}")
def buscar_productos(
    texto: str,
    usuario: dict | None = Depends(obtener_usuario_opcional)
):

    productos = []

    resultados = db.productos.find(
        {
            "activo": True,
            "$or": [

                {
                    "nombre": {
                        "$regex": re.escape(texto),
                        "$options": "i"
                    }
                },

                {
                    "codigo": {
                        "$regex": re.escape(texto),
                        "$options": "i"
                    }
                },

                {
                    "sku": {
                        "$regex": re.escape(texto),
                        "$options": "i"
                    }
                }

            ]
        }
    )

    productos.extend(productos_para_usuario(resultados, usuario))

    return _con_entrega(productos)


# =====================================
# FILTRAR POR CATEGORIA
# =====================================

@router.get("/categoria/{categoria}")
def productos_por_categoria(
    categoria: str,
    usuario: dict | None = Depends(obtener_usuario_opcional)
):

    productos = []

    resultados = db.productos.find(
        {
            "categoria": categoria,
            "activo": True
        }
    )

    productos.extend(productos_para_usuario(resultados, usuario))

    return _con_entrega(productos)


# =====================================
# OBTENER PRODUCTO
# =====================================

@router.get("/{codigo}")
def obtener_producto(
    codigo: str,
    usuario: dict | None = Depends(obtener_usuario_opcional)
):

    producto = db.productos.find_one(
        {
            "codigo": codigo,
            "activo": True
        }
    )

    if not producto:

        raise HTTPException(
            status_code=404,
            detail="Producto no encontrado"
        )

    return _con_entrega([producto_para_usuario(producto, usuario)], con_proveedor=True)[0]


# =====================================
# CREAR PRODUCTO
# =====================================

@router.post("/")
def crear_producto(
    producto: Producto,
    _: dict = Depends(verificar_admin)
):

    codigo_existente = db.productos.find_one(
        {
            "codigo": producto.codigo
        }
    )

    if codigo_existente:

        raise HTTPException(
            status_code=400,
            detail="El código ya existe"
        )

    sku_existente = db.productos.find_one(
        {
            "sku": producto.sku
        }
    )

    if sku_existente:

        raise HTTPException(
            status_code=400,
            detail="El SKU ya existe"
        )

    documento = producto.model_dump()
    if documento.get("precio_base") is None:
        documento["precio_base"] = documento.get("precio")
    resultado = db.productos.insert_one(documento)

    return {

        "ok": True,

        "mensaje":
        "Producto creado correctamente",

        "id":
        str(
            resultado.inserted_id
        )
    }


# =====================================
# ACTUALIZAR PRODUCTO
# =====================================

@router.put("/{codigo}")
def actualizar_producto(
    codigo: str,
    producto: Producto,
    _: dict = Depends(verificar_admin)
):

    if producto.codigo != codigo and db.productos.find_one({"codigo": producto.codigo}):
        raise HTTPException(status_code=409, detail="El código ya pertenece a otro producto")

    sku_existente = db.productos.find_one({"sku": producto.sku})
    if sku_existente and sku_existente.get("codigo") != codigo:
        raise HTTPException(status_code=409, detail="El SKU ya pertenece a otro producto")

    resultado = db.productos.update_one(

        {
            "codigo": codigo
        },

        {
            "$set":
            {
                clave: valor
                for clave, valor in producto.model_dump().items()
                if clave not in ("a_pedido", "venta_habilitada", "precio_base", "coeficiente", "tipo", "modelo")
                or clave in producto.model_fields_set
            }
        }
    )

    if resultado.matched_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Producto no encontrado"
        )

    return {

        "ok": True,

        "mensaje":
        "Producto actualizado"
    }


@router.patch("/precio-mayorista/{codigo}")
def actualizar_precio_mayorista(
    codigo: str,
    datos: PrecioMayoristaActualizado,
    _: dict = Depends(verificar_admin)
):
    resultado = db.productos.update_one(
        {"codigo": codigo},
        {"$set": {"precio_mayorista": datos.precio_mayorista}},
    )
    if resultado.matched_count == 0:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return {"ok": True, "precio_mayorista": datos.precio_mayorista}


# =====================================
# PRECIOS: BASE × COEFICIENTE
# =====================================

@router.post("/precios-masivo")
def cambiar_precios_masivo(
    datos: CambioPrecioMasivo,
    _: dict = Depends(verificar_admin)
):
    """Aplica un coeficiente (o margen %) a todos los productos del filtro.

    Con ``dry_run`` (por defecto) sólo devuelve la vista previa sin guardar.
    """
    coeficiente = _coeficiente_pedido(datos.coeficiente, datos.porcentaje, obligatorio=True)
    codigos = datos.codigos
    if datos.proveedor_id:
        codigos_proveedor = [
            o.get("producto_codigo") for o in db.ofertas_proveedor.find(
                {"proveedor_id": datos.proveedor_id, "activo": {"$ne": False}}, {"producto_codigo": 1}
            )
        ]
        maestros = list(codigos_proveedor)
        for hijo in db.productos.find({"maestro_codigo": {"$in": maestros}}, {"codigo": 1}):
            codigos_proveedor.append(hijo.get("codigo"))
        if codigos:
            codigos = [c for c in codigos if c in set(codigos_proveedor)]
        else:
            codigos = codigos_proveedor
        if not codigos:
            codigos = ["__sin_productos_del_proveedor__"]
    filtro = filtro_masivo(
        categoria=datos.categoria or datos.rubro,
        marca=datos.marca,
        tipo=datos.tipo,
        proveedor=datos.proveedor,
        texto=datos.texto,
        codigos=codigos,
    )

    cambios = []
    sin_precio = []
    for producto in db.productos.find(filtro):
        cambio = calcular_cambio(producto, coeficiente=coeficiente, redondeo=datos.redondeo)
        if cambio is None:
            sin_precio.append(producto.get("codigo"))
        else:
            cambios.append(cambio)

    if not datos.dry_run:
        for cambio in cambios:
            db.productos.update_one(
                {"codigo": cambio["codigo"], "activo": True},
                {"$set": {
                    "precio_base": cambio["precio_base"],
                    "coeficiente": cambio["coeficiente"],
                    "precio": cambio["precio_nuevo"],
                }},
            )

    return {
        "ok": True,
        "dry_run": datos.dry_run,
        "coeficiente": coeficiente,
        "afectados": len(cambios),
        "sin_precio_base": len(sin_precio),
        "codigos_sin_precio_base": sin_precio[:50],
        "suben": sum(1 for c in cambios if (c["precio_actual"] or 0) < c["precio_nuevo"]),
        "bajan": sum(1 for c in cambios if (c["precio_actual"] or 0) > c["precio_nuevo"]),
        "vista_previa": cambios[:MAXIMO_VISTA_PREVIA],
    }


def _filtro_categorias_consulta() -> dict:
    """Productos de las categorías que nunca se venden por carrito (con variantes de
    mayúsculas/acentos, sin regex para poder usar el índice de categoría)."""
    variantes = set()
    for nombre in CATEGORIAS_SIEMPRE_CONSULTA:
        variantes.update({nombre, nombre.upper(), nombre.lower()})
    return {"categoria": {"$in": sorted(variantes)}}


def filtro_estado_masivo(datos: CambioEstadoMasivo) -> tuple[dict, dict]:
    """Devuelve (filtro de los productos elegidos, filtro de los que cambian).

    Usa los mismos criterios que el listado del panel (categoría exacta, rubro y
    proveedor sin distinguir mayúsculas/acentos, marca con EMTOP inferida y texto
    por palabras), así la vista previa coincide con lo que se ve en la tabla.
    """
    rubro = datos.rubro or datos.subcategoria or datos.tipo
    criterios = {
        "categoria": datos.categoria, "subcategoria": rubro, "marca": datos.marca,
        "proveedor": datos.proveedor, "buscar": datos.texto,
    }
    codigos = [str(c).strip() for c in (datos.codigos or []) if str(c).strip()]
    extras = {"venta": datos.venta, "sin_sku": datos.sin_sku}
    if not any(str(v or "").strip() for v in criterios.values()) and not codigos and not datos.venta and not datos.sin_sku:
        raise HTTPException(
            status_code=400,
            detail="Elegí al menos un filtro (categoría, rubro, marca, proveedor, texto o códigos).",
        )
    if datos.accion == "mostrar":
        estado = "inactivos"
    elif datos.accion == "ocultar":
        estado = "activos"
    else:
        estado = datos.estado
    parametros = {clave: valor for clave, valor in criterios.items() if str(valor or "").strip()}
    parametros.update({clave: valor for clave, valor in extras.items() if valor})
    parametros["estado"] = estado
    condiciones = [catalogo_service.armar_filtro(parametros, admin=True)]
    if codigos:
        condiciones.append({"codigo": {"$in": codigos}})
    # Nunca tocar los artículos basura ("string" / sin categoría).
    condiciones.append({"categoria": {"$nin": catalogo_service.CATEGORIAS_INVALIDAS}})
    elegidos = {"$and": [c for c in condiciones if c]}

    if datos.accion == "habilitar_venta":
        cambia = {"$or": [{"venta_habilitada": False}, {"solo_consulta": True}]}
    elif datos.accion == "solo_consulta":
        cambia = {"$or": [{"venta_habilitada": {"$ne": False}}, {"solo_consulta": {"$ne": True}}]}
    elif datos.accion == "mostrar":
        cambia = {"activo": {"$ne": True}}
    else:
        cambia = {"activo": True}
    return elegidos, {"$and": [elegidos, cambia]}


@router.post("/estado-masivo")
def cambiar_estado_masivo(
    datos: CambioEstadoMasivo,
    usuario: dict = Depends(verificar_admin)
):
    """Habilita la venta / pasa a sólo consulta, o muestra / oculta en la tienda,
    todos los productos del filtro (ej.: Repuestos → FRENOS → marca FREMEC).

    Con ``dry_run`` (por defecto) devuelve cuántos cambian y una muestra. Al
    aplicar exige ``motivo`` (queda en Auditoría) y usa ``update_many``.
    Aceites (Lubricantes) y neumáticos no se habilitan para el carrito: se saltean.
    """
    elegidos, cambian = filtro_estado_masivo(datos)
    excluidos = 0
    if datos.accion == "habilitar_venta":
        excluidos = db.productos.count_documents({"$and": [cambian, _filtro_categorias_consulta()]})
        cambian = {"$and": [cambian, {"categoria": {"$nin": _filtro_categorias_consulta()["categoria"]["$in"]}}]}

    coinciden = db.productos.count_documents(elegidos)
    afectados = db.productos.count_documents(cambian)
    proyeccion = {
        "_id": 0, "codigo": 1, "nombre": 1, "categoria": 1, "tipo": 1, "marca": 1,
        "proveedor": 1, "activo": 1, "venta_habilitada": 1, "solo_consulta": 1,
    }
    muestra = list(
        db.productos.find(cambian, proyeccion).sort([("codigo", 1)]).limit(MAXIMO_MUESTRA_ESTADO)
    )
    respuesta = {
        "ok": True,
        "dry_run": datos.dry_run,
        "accion": datos.accion,
        "descripcion": _ACCIONES_ESTADO[datos.accion],
        "coinciden": coinciden,
        "afectados": afectados,
        "ya_estaban": max(0, coinciden - afectados - excluidos),
        "omitidos_solo_consulta": excluidos,
        "aviso_solo_consulta": (
            f"{excluidos} aceites/neumáticos no se habilitan: siempre son sólo de consulta."
            if excluidos else ""
        ),
        "vista_previa": [{k: v for k, v in p.items() if k != "_id"} for p in muestra],
    }
    if datos.dry_run:
        return respuesta

    motivo = (datos.motivo or "").strip()
    if len(motivo) < MOTIVO_MINIMO:
        raise HTTPException(
            status_code=400,
            detail="Indicá el motivo del cambio masivo (mínimo 5 caracteres). Queda registrado en Auditoría.",
        )
    if datos.accion == "habilitar_venta":
        cambios = {"venta_habilitada": True, "solo_consulta": False}
    elif datos.accion == "solo_consulta":
        cambios = {"venta_habilitada": False, "solo_consulta": True}
    else:
        cambios = {"activo": datos.accion == "mostrar"}
    resultado = db.productos.update_many(cambian, {"$set": cambios})
    modificados = getattr(resultado, "modified_count", afectados)
    filtros_usados = {
        clave: valor for clave, valor in {
            "categoria": datos.categoria, "rubro": datos.rubro or datos.subcategoria or datos.tipo,
            "marca": datos.marca, "proveedor": datos.proveedor, "texto": datos.texto,
            "venta": datos.venta, "sin_sku": datos.sin_sku or None,
            "estado": datos.estado if datos.accion in ("habilitar_venta", "solo_consulta") else None,
            "codigos": len(datos.codigos or []) or None,
        }.items() if valor not in (None, "")
    }
    auditoria_service.registrar(
        db, usuario, "producto", f"masivo_{datos.accion}", "masivo",
        None, cambios,
        extra={
            "filtros": filtros_usados, "modificados": modificados, "coinciden": coinciden,
            "omitidos_solo_consulta": excluidos,
            "codigos_muestra": [p.get("codigo") for p in muestra],
        },
        motivo=motivo, sensible=True,
    )
    respuesta.update({"modificados": modificados, "motivo": motivo})
    return respuesta


@router.post("/precios-migrar")
def migrar_precio_base(
    dry_run: bool = Query(default=True),
    _: dict = Depends(verificar_admin)
):
    """Copia el precio publicado a precio_base (coeficiente 1.0) donde falte.

    No cambia ningún precio visible: sólo completa la base para poder usar
    coeficientes después.
    """
    filtro = {"precio_base": None, "precio": {"$ne": None}}
    pendientes = db.productos.count_documents(filtro)
    if dry_run:
        return {"ok": True, "dry_run": True, "pendientes": pendientes}

    modificados = 0
    for producto in db.productos.find(filtro, {"_id": 1, "precio": 1, "coeficiente": 1}):
        db.productos.update_one(
            {"_id": producto["_id"]},
            {"$set": {
                "precio_base": producto.get("precio"),
                "coeficiente": 1.0 if producto.get("coeficiente") is None else producto["coeficiente"],
            }},
        )
        modificados += 1
    return {"ok": True, "dry_run": False, "modificados": modificados}


@router.patch("/{codigo}/precio")
def cambiar_precio_producto(
    codigo: str,
    datos: CambioPrecio,
    _: dict = Depends(verificar_admin)
):
    producto = db.productos.find_one({"codigo": codigo, "activo": True})
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    coeficiente = _coeficiente_pedido(datos.coeficiente, datos.porcentaje, obligatorio=False)
    if datos.precio_base is None and coeficiente is None:
        raise HTTPException(status_code=400, detail="Indicá un precio base, un coeficiente o un porcentaje.")

    cambio = calcular_cambio(
        producto,
        precio_base=datos.precio_base,
        coeficiente=coeficiente,
        redondeo=datos.redondeo,
    )
    if cambio is None:
        raise HTTPException(
            status_code=400,
            detail="El producto no tiene precio. Cargá primero un precio base.",
        )

    if not datos.dry_run:
        db.productos.update_one(
            {"codigo": codigo, "activo": True},
            {"$set": {
                "precio_base": cambio["precio_base"],
                "coeficiente": cambio["coeficiente"],
                "precio": cambio["precio_nuevo"],
            }},
        )
    return {"ok": True, "dry_run": datos.dry_run, **cambio}


@router.patch("/{codigo}")
def editar_producto(
    codigo: str,
    datos: EdicionProducto,
    _: dict = Depends(verificar_admin)
):
    cambios = {
        campo: getattr(datos, campo)
        for campo in datos.model_fields_set
        if getattr(datos, campo) is not None or campo == "precio_mayorista"
    }
    for campo in ("nombre", "sku", "marca", "proveedor", "categoria", "tipo", "modelo", "descripcion", "imagen", "unidad_medida"):
        if isinstance(cambios.get(campo), str):
            cambios[campo] = cambios[campo].strip()
    if cambios.get("nombre") == "" or cambios.get("categoria") == "":
        raise HTTPException(status_code=400, detail="El nombre y la categoría no pueden quedar vacíos.")
    if not cambios:
        raise HTTPException(status_code=400, detail="No se envió ningún cambio.")

    if cambios.get("sku"):
        sku_existente = db.productos.find_one({"sku": cambios["sku"], "activo": True})
        if sku_existente and sku_existente.get("codigo") != codigo:
            raise HTTPException(status_code=409, detail="El SKU ya pertenece a otro producto")

    if "venta_habilitada" in cambios:
        cambios["solo_consulta"] = not cambios["venta_habilitada"]

    resultado = db.productos.update_one({"codigo": codigo, "activo": True}, {"$set": cambios})
    if resultado.matched_count == 0:
        # El panel también edita productos ocultos (filtro "Inactivos"); antes
        # daba 404. Si no hay uno activo con ese código, se edita el oculto.
        oculto = db.productos.find_one({"codigo": codigo}, {"_id": 1})
        if not oculto:
            raise HTTPException(status_code=404, detail="Producto no encontrado")
        db.productos.update_one({"_id": oculto["_id"]}, {"$set": cambios})
    return {"ok": True, "mensaje": "Producto actualizado", "cambios": sorted(cambios)}


@router.patch("/{codigo}/tienda")
def cambiar_disponible_tienda(
    codigo: str,
    datos: DisponibleTienda,
    usuario: dict = Depends(verificar_admin)
):
    """Interruptor "Disponible en la tienda" de un producto (campo ``activo``).

    No disponible = no se ve en la tienda pero sigue en el panel (filtro
    "No disponibles"). No toca precio, venta habilitada ni solo consulta.
    """
    activo = db.productos.find_one({"codigo": codigo, "activo": True}, {"_id": 1})
    if datos.disponible:
        if activo:
            return {"ok": True, "codigo": codigo, "disponible": True, "cambio": False}
        candidatos = list(db.productos.find({"codigo": codigo}, {"_id": 1}).sort([("_id", -1)]).limit(1))
        if not candidatos:
            raise HTTPException(status_code=404, detail="Producto no encontrado")
        db.productos.update_one({"_id": candidatos[0]["_id"]}, {"$set": {"activo": True}})
    else:
        if not activo:
            if not db.productos.find_one({"codigo": codigo}, {"_id": 1}):
                raise HTTPException(status_code=404, detail="Producto no encontrado")
            return {"ok": True, "codigo": codigo, "disponible": False, "cambio": False}
        db.productos.update_many({"codigo": codigo, "activo": True}, {"$set": {"activo": False}})
    auditoria_service.registrar(
        db, usuario, "producto", "agregar_a_tienda" if datos.disponible else "sacar_de_tienda", codigo,
        {"activo": not datos.disponible}, {"activo": datos.disponible},
        motivo=(datos.motivo or "").strip() or None,
    )
    return {"ok": True, "codigo": codigo, "disponible": datos.disponible, "cambio": True}


# =====================================
# ACTUALIZAR STOCK
# =====================================

@router.put("/stock/{codigo}")
def actualizar_stock(
    codigo: str,
    stock: int = Query(ge=0),
    _: dict = Depends(verificar_admin)
):

    resultado = db.productos.update_one(

        {
            "codigo": codigo
        },

        {
            "$set": {
                "stock": stock
            }
        }
    )

    if resultado.matched_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Producto no encontrado"
        )

    return {

        "ok": True,

        "mensaje":
        "Stock actualizado"
    }


# =====================================
# ELIMINAR PRODUCTO
# =====================================

@router.delete("/{codigo}")
def eliminar_producto(
    codigo: str,
    _: dict = Depends(verificar_admin)
):

    resultado = db.productos.update_one(
        {
            "codigo": codigo
        },
        {
            "$set": {"activo": False}
        }
    )

    if resultado.matched_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Producto no encontrado"
        )

    return {

        "ok": True,

        "mensaje":
        "Producto eliminado"
    }
