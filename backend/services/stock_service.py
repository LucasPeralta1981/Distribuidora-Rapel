from datetime import datetime

from database.mongodb import db


# ==================================
# CONSULTAR STOCK
# ==================================

def obtener_stock(
    codigo_producto: str
):

    producto = db.productos.find_one(
        {
            "codigo": codigo_producto
        }
    )

    if not producto:

        return None

    return producto["stock"]


# ==================================
# VALIDAR STOCK
# ==================================

def validar_stock(
    codigo_producto: str,
    cantidad: int
):

    if cantidad <= 0:
        return False

    producto = db.productos.find_one(
        {
            "codigo": codigo_producto
        }
    )

    if not producto:

        return False

    return producto["stock"] >= cantidad


# ==================================
# DESCONTAR STOCK
# ==================================

def descontar_stock(
    codigo_producto: str,
    cantidad: int
):

    if cantidad <= 0:
        return False

    resultado = db.productos.update_one(
        {
            "codigo": codigo_producto,
            "stock": {"$gte": cantidad}
        },
        {
            "$inc": {"stock": -cantidad}
        }
    )

    if resultado.modified_count == 0:
        return False

    producto = db.productos.find_one(
        {"codigo": codigo_producto}
    )
    if not producto:
        return True

    nuevo_stock = producto["stock"]

    stock_minimo = producto.get(
        "stock_minimo",
        0
    )

    if nuevo_stock <= stock_minimo:

        alerta_existente = db.alertas.find_one(
            {
                "tipo": "STOCK",
                "codigo": codigo_producto
            }
        )

        if not alerta_existente:

            db.alertas.insert_one(

                {
                    "tipo":
                    "STOCK",

                    "codigo":
                    codigo_producto,

                    "producto":
                    producto["nombre"],

                    "mensaje":
                    "Stock crítico",

                    "stock":
                    nuevo_stock,

                    "stock_minimo":
                    stock_minimo,

                    "fecha":
                    datetime.now()
                }
            )

    return True


# ==================================
# SUMAR STOCK
# ==================================

def aumentar_stock(
    codigo_producto: str,
    cantidad: int
):

    if cantidad <= 0:
        return False

    resultado = db.productos.update_one(
        {
            "codigo": codigo_producto
        },
        {
            "$inc": {"stock": cantidad}
        }
    )

    return resultado.matched_count > 0


# ==================================
# VALIDAR STOCK DE TODO EL PEDIDO
# ==================================

def verificar_stock_pedido(
    items
):

    for item in items:

        if item.get("cantidad", 0) <= 0:
            return False

        producto = db.productos.find_one(
            {
                "codigo":
                item["codigo"]
            }
        )

        if not producto:

            return False

        if producto["stock"] < item["cantidad"]:

            return False

    return True
    
