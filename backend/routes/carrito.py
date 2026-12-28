from fastapi import APIRouter, Depends
from fastapi import HTTPException

from pydantic import BaseModel, Field

from database.mongodb import db

from models.carrito import (
    AgregarCarrito
)

from services.stock_service import (
    validar_stock
)

from services.cupon_service import (
    validar_cupon,
    calcular_descuento
)
from services.security_service import (
    obtener_usuario_actual,
    verificar_propietario_o_admin
)
from decimal import Decimal

from services.precio_service import precio_para_usuario
from services.descuento_service import calcular_linea, descuentos_vigentes


router = APIRouter(
    prefix="/carrito",
    tags=["Carrito"]
)


# ==========================================
# MODELO - ACTUALIZAR CANTIDAD
# ==========================================

class ActualizarCantidad(BaseModel):

    cantidad: int = Field(gt=0)


# ==========================================
# VER CARRITO
# ==========================================

@router.get("/{email}")
def ver_carrito(
    email: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    carrito = db.carritos.find_one(
        {
            "cliente_email": email
        }
    )

    if not carrito:

        return {
            "cliente_email": email,
            "items": [],
            "total": 0
        }

    items_actualizados = []
    descuentos = descuentos_vigentes(db, email)
    descuento_especial = Decimal("0.00")
    for item in carrito.get("items", []):
        item_actualizado = dict(item)
        producto = db.productos.find_one({"codigo": item.get("codigo")})
        cantidad = item.get("cantidad", 0)
        if producto and isinstance(cantidad, int) and cantidad > 0:
            precio = precio_para_usuario(producto, usuario)
            item_actualizado["precio"] = precio
            item_actualizado["subtotal"] = round(precio * cantidad, 2)
            if descuentos:
                linea = calcular_linea(descuentos, producto, Decimal(str(item_actualizado["subtotal"])))
                if linea["monto"] > 0:
                    item_actualizado["descuento_especial_pct"] = linea["porcentaje"]
                    item_actualizado["descuento_especial"] = float(linea["monto"])
                    descuento_especial += linea["monto"]
        items_actualizados.append(item_actualizado)

    carrito["items"] = items_actualizados
    carrito["total"] = round(
        sum(float(item.get("subtotal", 0)) for item in items_actualizados), 2
    )
    if descuento_especial > 0:
        # Informativo: el pedido lo vuelve a calcular con el catálogo vigente.
        carrito["descuento_especial"] = float(descuento_especial)

    carrito["_id"] = str(
        carrito["_id"]
    )

    return carrito


# ==========================================
# AGREGAR PRODUCTO
# ==========================================

@router.post("/agregar")
def agregar_producto(
    data: AgregarCarrito,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(data.cliente_email, usuario)

    producto = db.productos.find_one(
        {
            "codigo": data.codigo_producto
        }
    )

    if not producto:

        raise HTTPException(
            status_code=404,
            detail="Producto no encontrado"
        )

    if producto.get("venta_habilitada") is False:
        raise HTTPException(
            status_code=409,
            detail="Este producto es sólo de consulta. Escribinos por WhatsApp."
        )

    if not validar_stock(
        data.codigo_producto,
        data.cantidad
    ):

        raise HTTPException(
            status_code=400,
            detail="Stock insuficiente"
        )

    precio = precio_para_usuario(producto, usuario)

    carrito = db.carritos.find_one(
        {
            "cliente_email":
            data.cliente_email
        }
    )

    # --------------------------------------
    # SI NO EXISTE CARRITO
    # --------------------------------------

    if not carrito:

        item = {

            "codigo":
            producto["codigo"],

            "sku":
            producto.get(
                "sku",
                producto["codigo"]
            ),

            "nombre":
            producto["nombre"],

            "precio":
            precio,

            "cantidad":
            data.cantidad,

            "subtotal":
            precio
            *
            data.cantidad
        }

        db.carritos.insert_one(
            {

                "cliente_email":
                data.cliente_email,

                "items":
                [item],

                "total":
                item["subtotal"]
            }
        )

        return {

            "ok": True,

            "mensaje":
            "Producto agregado"
        }

    # --------------------------------------
    # CARRITO EXISTENTE
    # --------------------------------------

    items = carrito.get(
        "items",
        []
    )

    encontrado = False

    for item in items:

        if (
            item["codigo"]
            ==
            data.codigo_producto
        ):

            item["cantidad"] += (
                data.cantidad
            )

            item["precio"] = precio

            item["subtotal"] = (
                item["cantidad"]
                *
                item["precio"]
            )

            encontrado = True

            break

    # --------------------------------------
    # PRODUCTO NUEVO EN EL CARRITO
    # --------------------------------------

    if not encontrado:

        items.append(
            {

                "codigo":
                producto["codigo"],

                "sku":
                producto.get(
                    "sku",
                    producto["codigo"]
                ),

                "nombre":
                producto["nombre"],

                "precio":
                precio,

                "cantidad":
                data.cantidad,

                "subtotal":
                precio
                *
                data.cantidad
            }
        )

    total = sum(
        item["subtotal"]
        for item in items
    )

    db.carritos.update_one(
        {
            "_id":
            carrito["_id"]
        },
        {
            "$set":
            {
                "items":
                items,

                "total":
                total
            }
        }
    )

    return {

        "ok": True,

        "mensaje":
        "Carrito actualizado"
    }


# ==========================================
# ACTUALIZAR CANTIDAD
# ==========================================

@router.put(
    "/cantidad/{email}/{codigo}"
)
def actualizar_cantidad(
    email: str,
    codigo: str,
    data: ActualizarCantidad,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    # --------------------------------------
    # VALIDAR CANTIDAD
    # --------------------------------------

    if data.cantidad < 1:

        raise HTTPException(
            status_code=400,
            detail="La cantidad debe ser mayor a 0"
        )

    # --------------------------------------
    # BUSCAR CARRITO
    # --------------------------------------

    carrito = db.carritos.find_one(
        {
            "cliente_email": email
        }
    )

    if not carrito:

        raise HTTPException(
            status_code=404,
            detail="Carrito no encontrado"
        )

    # --------------------------------------
    # BUSCAR PRODUCTO
    # --------------------------------------

    producto = db.productos.find_one(
        {
            "codigo": codigo
        }
    )

    if not producto:

        raise HTTPException(
            status_code=404,
            detail="Producto no encontrado"
        )

    if producto.get("venta_habilitada") is False:
        raise HTTPException(
            status_code=409,
            detail="Este producto es sólo de consulta. Escribinos por WhatsApp."
        )

    # --------------------------------------
    # VALIDAR STOCK
    # --------------------------------------

    stock = producto.get(
        "stock",
        0
    )

    if not producto.get("a_pedido") and data.cantidad > stock:

        raise HTTPException(
            status_code=400,
            detail=(
                f"Stock insuficiente. "
                f"Stock disponible: {stock}"
            )
        )

    # --------------------------------------
    # BUSCAR ITEM
    # --------------------------------------

    encontrado = False

    items = carrito.get(
        "items",
        []
    )

    for item in items:

        if item.get("codigo") == codigo:

            item["cantidad"] = (
                data.cantidad
            )

            item["precio"] = precio_para_usuario(producto, usuario)

            item["subtotal"] = (
                item["precio"]
                *
                item["cantidad"]
            )

            encontrado = True

            break

    if not encontrado:

        raise HTTPException(
            status_code=404,
            detail=(
                "Producto no encontrado "
                "en el carrito"
            )
        )

    # --------------------------------------
    # RECALCULAR TOTAL
    # --------------------------------------

    total = sum(
        item.get("subtotal", 0)
        for item in items
    )

    # --------------------------------------
    # GUARDAR CARRITO
    # --------------------------------------

    db.carritos.update_one(
        {
            "_id":
            carrito["_id"]
        },
        {
            "$set":
            {
                "items":
                items,

                "total":
                total
            }
        }
    )

    carrito["items"] = items
    carrito["total"] = total
    carrito["_id"] = str(
        carrito["_id"]
    )

    return {

        "ok": True,

        "mensaje":
        "Cantidad actualizada",

        "carrito":
        carrito
    }


# ==========================================
# ELIMINAR ITEM
# ==========================================

@router.delete(
    "/item/{email}/{codigo}"
)
def eliminar_item(
    email: str,
    codigo: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    carrito = db.carritos.find_one(
        {
            "cliente_email":
            email
        }
    )

    if not carrito:

        raise HTTPException(
            status_code=404,
            detail="Carrito no encontrado"
        )

    nuevos_items = []

    encontrado = False

    for item in carrito.get(
        "items",
        []
    ):

        if item["codigo"] != codigo:

            nuevos_items.append(
                item
            )

        else:

            encontrado = True

    if not encontrado:

        raise HTTPException(
            status_code=404,
            detail=(
                "Producto no encontrado "
                "en el carrito"
            )
        )

    total = sum(
        item["subtotal"]
        for item in nuevos_items
    )

    db.carritos.update_one(
        {
            "_id":
            carrito["_id"]
        },
        {
            "$set":
            {
                "items":
                nuevos_items,

                "total":
                total
            }
        }
    )

    return {

        "ok": True,

        "mensaje":
        "Producto eliminado"
    }


# ==========================================
# VACIAR CARRITO
# ==========================================

@router.delete(
    "/vaciar/{email}"
)
def vaciar_carrito(
    email: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    db.carritos.delete_one(
        {
            "cliente_email":
            email
        }
    )

    return {

        "ok": True,

        "mensaje":
        "Carrito vaciado"
    }


# ==========================================
# APLICAR CUPON
# ==========================================

@router.post(
    "/aplicar-cupon/{email}/{codigo}"
)
def aplicar_cupon(
    email: str,
    codigo: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    carrito = db.carritos.find_one(
        {
            "cliente_email":
            email
        }
    )

    if not carrito:

        raise HTTPException(
            status_code=404,
            detail="Carrito no encontrado"
        )

    cupon = validar_cupon(
        codigo
    )

    if not cupon:

        raise HTTPException(
            status_code=400,
            detail="Cupón inválido"
        )

    descuento = calcular_descuento(
        carrito["total"],
        codigo
    )

    db.carritos.update_one(
        {
            "_id":
            carrito["_id"]
        },
        {
            "$set":
            {

                "cupon":
                codigo,

                "descuento":
                descuento
            }
        }
    )

    return {

        "ok": True,

        "cupon":
        codigo,

        "descuento":
        descuento,

        "total_final":
        carrito["total"]
        -
        descuento
    }


# ==========================================
# QUITAR CUPON
# ==========================================

@router.delete(
    "/quitar-cupon/{email}"
)
def quitar_cupon(
    email: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    carrito = db.carritos.find_one(
        {
            "cliente_email":
            email
        }
    )

    if not carrito:

        raise HTTPException(
            status_code=404,
            detail="Carrito no encontrado"
        )

    db.carritos.update_one(
        {
            "_id":
            carrito["_id"]
        },
        {
            "$set":
            {

                "cupon":
                None,

                "descuento":
                0
            }
        }
    )

    return {

        "ok": True
    }
