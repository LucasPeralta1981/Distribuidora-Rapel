from bson import ObjectId

from database.mongodb import db

from services.stock_service import (
    aumentar_stock
)


# ==========================================
# BUSCAR PEDIDO POR PREFERENCE ID
# ==========================================

def buscar_por_preference_id(
    preference_id: str
):

    return db.pedidos.find_one(
        {
            "preference_id":
            preference_id
        }
    )


# ==========================================
# OBTENER PEDIDO POR ID
# ==========================================

def obtener_pedido_por_id(
    pedido_id
):

    try:

        return db.pedidos.find_one(
            {
                "_id":
                ObjectId(
                    str(pedido_id)
                )
            }
        )

    except Exception:

        return None


# ==========================================
# MARCAR PEDIDO PAGADO
# ==========================================

def marcar_pagado(
    pedido_id
):

    resultado = db.pedidos.update_one(

        {
            "_id":
            ObjectId(
                str(pedido_id)
            )
        },

        {
            "$set": {

                "estado":
                "PAGADO",

                "estado_pago":
                "APROBADO"
            }
        }
    )

    return (
        resultado.modified_count > 0
        or resultado.matched_count > 0
    )


# ==========================================
# MARCAR PEDIDO RECHAZADO
# ==========================================

def marcar_rechazado(
    pedido_id
):

    resultado = db.pedidos.update_one(

        {
            "_id":
            ObjectId(
                str(pedido_id)
            ),
            "estado_pago": {"$ne": "APROBADO"}
        },

        {
            "$set": {

                "estado":
                "RECHAZADO",

                "estado_pago":
                "RECHAZADO"
            }
        }
    )

    return (
        resultado.modified_count > 0
        or resultado.matched_count > 0
    )


# ==========================================
# DEVOLVER STOCK DEL PEDIDO
# ==========================================

def devolver_stock_pedido(
    pedido_id
):

    try:
        object_id = ObjectId(str(pedido_id))
    except Exception:
        return False

    pedido = db.pedidos.find_one_and_update(
        {
            "_id": object_id,
            "stock_devuelto": {"$ne": True}
        },
        {
            "$set": {"stock_devuelto": True}
        },
        return_document=False
    )

    if not pedido:

        existente = db.pedidos.find_one({"_id": object_id})
        if existente and existente.get("stock_devuelto") is True:
            return True

        return False

    for item in pedido.get(
        "items",
        []
    ):

        aumentar_stock(

            item["codigo"],

            item["cantidad"]
        )

    return True
