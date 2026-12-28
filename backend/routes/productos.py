import re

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
from services import catalogo_service
from services.precio_service import producto_para_usuario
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
    return [
        producto_para_usuario(producto, usuario)
        for producto in db.productos.find({"activo": True})
    ]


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
    return catalogo_service.listar(db.productos, parametros, usuario)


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
    _: dict = Depends(verificar_admin)
):
    """Valores para los selectores del panel (rubros, marcas, proveedores, tipos)
    de los productos activos, sin descargar el catálogo."""
    filtro = {"activo": True}
    return {
        campo: [g["valor"] for g in catalogo_service.contar_por(db.productos, filtro, origen)]
        for campo, origen in (
            ("categorias", "categoria"), ("marcas", "marca"),
            ("proveedores", "proveedor"), ("tipos", "tipo"),
        )
    }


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
    return [producto_para_usuario(producto, usuario) for producto in cursor]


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

    for producto in resultados:

        productos.append(producto_para_usuario(producto, usuario))

    return productos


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

    for producto in resultados:

        productos.append(producto_para_usuario(producto, usuario))

    return productos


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

    return producto_para_usuario(producto, usuario)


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
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return {"ok": True, "mensaje": "Producto actualizado", "cambios": sorted(cambios)}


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
