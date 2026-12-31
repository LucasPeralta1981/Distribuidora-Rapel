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
from services import combo_service, entrega_service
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


class AgregarCombo(BaseModel):

    cliente_email: str

    oferta_id: str = Field(min_length=1, max_length=40)

    opcion_id: str = Field(min_length=1, max_length=40)

    cantidad: int = Field(default=1, gt=0, le=combo_service.MAXIMO_CANTIDAD_COMBO)


def _resolver_combo_o_409(codigo: str = None, oferta_id: str = None, opcion_id: str = None) -> dict:
    try:
        if codigo is not None:
            return combo_service.resolver_codigo(db, codigo)
        return combo_service.resolver(db, oferta_id, opcion_id)
    except combo_service.ComboNoDisponible as error:
        raise HTTPException(status_code=409, detail=error.mensaje)


def _total_items(items) -> float:
    return round(sum(
        float(item.get("subtotal", 0) or 0)
        for item in items
        if not item.get("no_disponible")
    ), 2)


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
    try:
        config_logistica = entrega_service.obtener_config(db)
    except Exception:
        config_logistica = None
    descuentos = descuentos_vigentes(db, email)
    descuento_especial = Decimal("0.00")
    for item in carrito.get("items", []):
        item_actualizado = dict(item)
        if combo_service.es_combo(item):
            # Combo de una oferta: precio y productos siempre desde la oferta guardada.
            cantidad = item.get("cantidad", 0)
            try:
                resuelto = combo_service.resolver_codigo(db, item.get("codigo"))
                if not isinstance(cantidad, int) or cantidad <= 0:
                    raise combo_service.ComboNoDisponible("La cantidad del combo no es válida.")
                item_actualizado = combo_service.linea_carrito(resuelto, cantidad)
            except combo_service.ComboNoDisponible as error:
                item_actualizado["no_disponible"] = True
                item_actualizado["mensaje"] = error.mensaje
                item_actualizado["subtotal"] = 0
            items_actualizados.append(item_actualizado)
            continue
        producto = db.productos.find_one({"codigo": item.get("codigo")})
        cantidad = item.get("cantidad", 0)
        if producto and isinstance(cantidad, int) and cantidad > 0:
            precio = precio_para_usuario(producto, usuario)
            item_actualizado["precio"] = precio
            item_actualizado["subtotal"] = round(precio * cantidad, 2)
            if config_logistica is not None and producto.get("venta_habilitada") is not False:
                # Plazo de entrega para el cliente (sin flete ni datos internos).
                entrega = entrega_service.entrega_producto(producto, config_logistica, cantidad)
                if entrega:
                    item_actualizado["entrega"] = entrega
            if descuentos:
                linea = calcular_linea(descuentos, producto, Decimal(str(item_actualizado["subtotal"])))
                if linea["monto"] > 0:
                    item_actualizado["descuento_especial_pct"] = linea["porcentaje"]
                    item_actualizado["descuento_especial"] = float(linea["monto"])
                    descuento_especial += linea["monto"]
        items_actualizados.append(item_actualizado)

    carrito["items"] = items_actualizados
    carrito["total"] = _total_items(items_actualizados)
    if descuento_especial > 0:
        # Informativo: el pedido lo vuelve a calcular con el catálogo vigente.
        carrito["descuento_especial"] = float(descuento_especial)

    # QA 29/12: el descuento del cupón quedaba guardado con el subtotal del
    # momento en que se aplicó; si después cambiaba la cantidad, el carrito
    # mostraba un descuento viejo. Se recalcula igual que al crear el pedido.
    if carrito.get("cupon"):
        base_cupon = max(0.0, float(carrito["total"]) - float(descuento_especial))
        try:
            descuento_cupon = float(calcular_descuento(base_cupon, carrito["cupon"]) or 0)
        except Exception:
            descuento_cupon = 0.0
        carrito["descuento"] = round(min(max(descuento_cupon, 0.0), base_cupon), 2)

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
            item.get("codigo")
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

    total = _total_items(items)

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
# AGREGAR OPCIÓN DE COMPRA DE UNA OFERTA (COMBO)
# ==========================================

@router.post("/agregar-combo")
def agregar_combo(
    data: AgregarCombo,
    usuario: dict = Depends(obtener_usuario_actual)
):
    """Agrega un combo de "Ofertas del día" como una sola línea, al precio de la oferta.

    Los productos del combo pueden ser "sólo consulta": el administrador los
    eligió para la oferta. Sueltos siguen sin poder agregarse.
    """
    verificar_propietario_o_admin(data.cliente_email, usuario)

    resuelto = _resolver_combo_o_409(oferta_id=data.oferta_id, opcion_id=data.opcion_id)

    carrito = db.carritos.find_one({"cliente_email": data.cliente_email})
    items = list((carrito or {}).get("items", []))

    cantidad = data.cantidad
    posicion = None
    for indice, item in enumerate(items):
        if item.get("codigo") == resuelto["codigo"]:
            posicion = indice
            cantidad += int(item.get("cantidad", 0) or 0)
            break

    if cantidad > combo_service.MAXIMO_CANTIDAD_COMBO:
        raise HTTPException(
            status_code=400,
            detail=f"Podés llevar hasta {combo_service.MAXIMO_CANTIDAD_COMBO} unidades de este combo."
        )
    if not combo_service.hay_stock(resuelto, cantidad):
        raise HTTPException(status_code=400, detail="Stock insuficiente para este combo")

    linea = combo_service.linea_carrito(resuelto, cantidad)
    if posicion is None:
        items.append(linea)
    else:
        items[posicion] = linea

    total = _total_items(items)
    if carrito:
        db.carritos.update_one({"_id": carrito["_id"]}, {"$set": {"items": items, "total": total}})
    else:
        db.carritos.insert_one({"cliente_email": data.cliente_email, "items": items, "total": total})

    return {"ok": True, "mensaje": "Combo agregado", "item": linea}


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

    if combo_service.es_codigo_combo(codigo):
        return _actualizar_cantidad_combo(carrito, codigo, data.cantidad)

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

    total = _total_items(items)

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


def _actualizar_cantidad_combo(carrito: dict, codigo: str, cantidad: int):
    items = carrito.get("items", [])
    posicion = next((i for i, item in enumerate(items) if item.get("codigo") == codigo), None)
    if posicion is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado en el carrito")
    if cantidad > combo_service.MAXIMO_CANTIDAD_COMBO:
        raise HTTPException(
            status_code=400,
            detail=f"Podés llevar hasta {combo_service.MAXIMO_CANTIDAD_COMBO} unidades de este combo."
        )
    resuelto = _resolver_combo_o_409(codigo=codigo)
    if not combo_service.hay_stock(resuelto, cantidad):
        raise HTTPException(status_code=400, detail="Stock insuficiente para este combo")
    items[posicion] = combo_service.linea_carrito(resuelto, cantidad)
    total = _total_items(items)
    db.carritos.update_one({"_id": carrito["_id"]}, {"$set": {"items": items, "total": total}})
    carrito["items"] = items
    carrito["total"] = total
    carrito["_id"] = str(carrito["_id"])
    return {"ok": True, "mensaje": "Cantidad actualizada", "carrito": carrito}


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

        if item.get("codigo") != codigo:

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

    total = _total_items(nuevos_items)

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
