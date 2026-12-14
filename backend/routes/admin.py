from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException

from database.mongodb import db
from services.security_service import verificar_admin
from services.pedido_service import devolver_stock_pedido
from services.factura_service import crear_factura
from pydantic import BaseModel
from datetime import datetime, timezone


class RegistrarPago(BaseModel):
    medio: str = "EFECTIVO"
    nota: str = ""


MEDIOS_PAGO_MANUAL = {"EFECTIVO", "TRANSFERENCIA", "MERCADOPAGO", "TARJETA", "OTRO"}

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(verificar_admin)]
)


# ==========================================
# DASHBOARD
# ==========================================

@router.get("/dashboard")
def dashboard_admin():

    productos = db.productos.count_documents({})

    clientes = db.clientes.count_documents({})

    pedidos = db.pedidos.count_documents({})

    pedidos_pagados = db.pedidos.count_documents(
        {
            "estado_pago": "APROBADO"
        }
    )

    pedidos_pendientes = db.pedidos.count_documents(
        {
            "estado": "PENDIENTE"
        }
    )

    facturacion = 0

    for pedido in db.pedidos.find(
        {
            "estado_pago": "APROBADO"
        }
    ):

        facturacion += pedido.get(
            "total",
            0
        )

    stock_critico = 0

    for producto in db.productos.find():

        if producto.get(
            "stock",
            0
        ) <= producto.get(
            "stock_minimo",
            0
        ):

            stock_critico += 1

    return {

        "productos":
        productos,

        "clientes":
        clientes,

        "pedidos":
        pedidos,

        "pedidos_pagados":
        pedidos_pagados,

        "pedidos_pendientes":
        pedidos_pendientes,

        "facturacion":
        facturacion,

        "stock_critico":
        stock_critico
    }


# ==========================================
# TODOS LOS PEDIDOS
# ==========================================

@router.get("/pedidos")
def listar_pedidos_admin():

    pedidos = []

    for pedido in db.pedidos.find():

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            pedido
        )

    return pedidos


# ==========================================
# PEDIDOS PENDIENTES
# ==========================================

@router.get("/pedidos/pendientes")
def pedidos_pendientes():

    pedidos = []

    for pedido in db.pedidos.find(
        {
            "estado": "PENDIENTE"
        }
    ):

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            pedido
        )

    return pedidos


# ==========================================
# PEDIDOS PREPARANDO
# ==========================================

@router.get("/pedidos/preparando")
def pedidos_preparando():

    pedidos = []

    for pedido in db.pedidos.find(
        {
            "estado": "PREPARANDO"
        }
    ):

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            pedido
        )

    return pedidos


# ==========================================
# PEDIDOS DESPACHADOS
# ==========================================

@router.get("/pedidos/despachados")
def pedidos_despachados():

    pedidos = []

    for pedido in db.pedidos.find(
        {
            "estado": "DESPACHADO"
        }
    ):

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            pedido
        )

    return pedidos


# ==========================================
# PEDIDOS ENTREGADOS
# ==========================================

@router.get("/pedidos/entregados")
def pedidos_entregados():

    pedidos = []

    for pedido in db.pedidos.find(
        {
            "estado": "ENTREGADO"
        }
    ):

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            pedido
        )

    return pedidos


# ==========================================
# PEDIDOS CANCELADOS
# ==========================================

@router.get("/pedidos/cancelados")
def pedidos_cancelados():

    pedidos = []

    for pedido in db.pedidos.find(
        {
            "estado": "CANCELADO"
        }
    ):

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            pedido
        )

    return pedidos


# ==========================================
# ALERTAS
# ==========================================

@router.get("/alertas")
def alertas():

    resultado = []

    for alerta in db.alertas.find():

        alerta["_id"] = str(
            alerta["_id"]
        )

        resultado.append(
            alerta
        )

    return resultado
    # ==========================================
# CAMBIAR ESTADO PEDIDO
# ==========================================

@router.put("/pedido/{pedido_id}/preparar")
def preparar_pedido(
    pedido_id: str
):

    resultado = db.pedidos.update_one(
        {
            "_id": ObjectId(pedido_id)
        },
        {
            "$set": {
                "estado": "PREPARANDO"
            }
        }
    )

    return {
        "ok": True,
        "estado": "PREPARANDO"
    }


@router.put("/pedido/{pedido_id}/despachar")
def despachar_pedido(
    pedido_id: str
):

    resultado = db.pedidos.update_one(
        {
            "_id": ObjectId(pedido_id)
        },
        {
            "$set": {
                "estado": "DESPACHADO"
            }
        }
    )

    return {
        "ok": True,
        "estado": "DESPACHADO"
    }


@router.put("/pedido/{pedido_id}/entregar")
def entregar_pedido(
    pedido_id: str
):

    resultado = db.pedidos.update_one(
        {
            "_id": ObjectId(pedido_id)
        },
        {
            "$set": {
                "estado": "ENTREGADO"
            }
        }
    )

    return {
        "ok": True,
        "estado": "ENTREGADO"
    }


@router.put("/pedido/{pedido_id}/cancelar")
def cancelar_pedido(
    pedido_id: str
):

    try:
        object_id = ObjectId(pedido_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Pedido inválido")

    pedido = db.pedidos.find_one({"_id": object_id})
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    if pedido.get("estado_pago") == "APROBADO":
        raise HTTPException(status_code=409, detail="No se puede cancelar un pedido pagado")

    if pedido.get("estado") == "CANCELADO":
        devolver_stock_pedido(pedido_id)
        return {"ok": True, "estado": "CANCELADO"}

    resultado = db.pedidos.update_one(
        {
            "_id": object_id,
            "estado": {"$ne": "CANCELADO"},
            "estado_pago": {"$ne": "APROBADO"}
        },
        {"$set": {"estado": "CANCELADO"}}
    )

    if resultado.modified_count:
        devolver_stock_pedido(pedido_id)

    return {
        "ok": True,
        "estado": "CANCELADO"
    }


# ==========================================
# REGISTRAR PAGO MANUAL (WhatsApp, efectivo, transferencia)
# ==========================================

@router.put("/pedido/{pedido_id}/registrar-pago")
def registrar_pago_manual(pedido_id: str, datos: RegistrarPago):
    medio = datos.medio.strip().upper()
    if medio not in MEDIOS_PAGO_MANUAL:
        raise HTTPException(status_code=400, detail="Medio de pago inválido")

    try:
        filtro = {"_id": ObjectId(pedido_id)}
    except Exception:
        raise HTTPException(status_code=400, detail="Pedido inválido")

    pedido = db.pedidos.find_one(filtro)
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    if pedido.get("estado") == "CANCELADO":
        raise HTTPException(status_code=409, detail="El pedido está cancelado")

    if pedido.get("estado_pago") != "APROBADO":
        db.pedidos.update_one(
            filtro,
            {"$set": {
                "estado_pago": "APROBADO",
                "medio_pago": medio,
                "nota_pago": datos.nota.strip(),
                "fecha_pago": datetime.now(timezone.utc),
            }},
        )

    factura = crear_factura(pedido_id)
    return {
        "ok": True,
        "mensaje": "Pago registrado",
        "numero_factura": (factura or {}).get("numero"),
    }
