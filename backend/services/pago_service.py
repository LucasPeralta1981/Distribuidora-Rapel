from datetime import datetime

from database.mongodb import db


# ==========================================
# REGISTRAR PAGO
# ==========================================

def registrar_pago(
    pedido_id,
    cliente_email,
    payment_id,
    monto,
    estado,
    medio_pago="Mercado Pago"
):

    # --------------------------------------
    # EVITAR PAGOS DUPLICADOS
    # --------------------------------------

    pago_existente = db.pagos.find_one(
        {
            "payment_id":
            str(payment_id)
        }
    )

    if pago_existente:

        db.pagos.update_one(
            {"_id": pago_existente["_id"]},
            {
                "$set": {
                    "estado": estado,
                    "monto": monto,
                    "medio_pago": medio_pago
                }
            }
        )

        pago_existente["estado"] = estado
        pago_existente["monto"] = monto
        pago_existente["medio_pago"] = medio_pago

        pago_existente["_id"] = str(
            pago_existente["_id"]
        )

        return pago_existente

    # --------------------------------------
    # CREAR PAGO
    # --------------------------------------

    pago = {

        "pedido_id":
        str(pedido_id),

        "cliente_email":
        cliente_email,

        "payment_id":
        str(payment_id),

        "monto":
        monto,

        "medio_pago":
        medio_pago,

        "estado":
        estado,

        "fecha":
        datetime.now()
    }

    resultado = db.pagos.insert_one(
        pago
    )

    pago["_id"] = str(
        resultado.inserted_id
    )

    return pago


# ==========================================
# LISTAR PAGOS
# ==========================================

def listar_pagos():

    pagos = []

    for pago in db.pagos.find():

        pago["_id"] = str(
            pago["_id"]
        )

        pagos.append(
            pago
        )

    return pagos


# ==========================================
# PAGOS POR PEDIDO
# ==========================================

def pagos_por_pedido(
    pedido_id
):

    pagos = []

    for pago in db.pagos.find(
        {
            "pedido_id":
            str(pedido_id)
        }
    ):

        pago["_id"] = str(
            pago["_id"]
        )

        pagos.append(
            pago
        )

    return pagos


# ==========================================
# PAGOS POR CLIENTE
# ==========================================

def pagos_por_cliente(
    email
):

    pagos = []

    for pago in db.pagos.find(
        {
            "cliente_email":
            email
        }
    ):

        pago["_id"] = str(
            pago["_id"]
        )

        pagos.append(
            pago
        )

    return pagos
