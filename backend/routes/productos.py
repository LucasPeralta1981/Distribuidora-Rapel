import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from database.mongodb import db
from models.producto import Producto
from services.precio_service import producto_para_usuario
from services.security_service import obtener_usuario_opcional, verificar_admin

router = APIRouter(
    prefix="/productos",
    tags=["Productos"]
)


class PrecioMayoristaActualizado(BaseModel):
    precio_mayorista: float | None = Field(default=None, ge=0)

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
# PRODUCTOS DESTACADOS
# =====================================

@router.get("/destacados")
def productos_destacados(
    usuario: dict | None = Depends(obtener_usuario_opcional)
):
    return [
        producto_para_usuario(producto, usuario)
        for producto in db.productos.find({"activo": True, "destacado": True})
    ]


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

    resultado = db.productos.insert_one(
        producto.model_dump()
    )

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
            producto.model_dump()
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
