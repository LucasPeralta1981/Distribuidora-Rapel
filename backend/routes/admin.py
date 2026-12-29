from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException

from database.mongodb import db
from services.security_service import verificar_admin
from services.pedido_service import devolver_stock_pedido
from services.factura_service import crear_factura
from pydantic import BaseModel, Field
from datetime import datetime, timezone

from services import auditoria_service, aviso_venta_service, estado_pedido_service, medios_pago_service


class RegistrarPago(BaseModel):
    medio: str = "EFECTIVO"
    # Etapa 4: el motivo/nota es obligatorio para marcar un pago (control interno).
    nota: str = Field(default="", max_length=500)
    referencia: str = Field(default="", max_length=120)


# Pedidos que todavía hay que preparar: los pendientes y los ya pagados
# (Mercado Pago o transferencia aprobada marcan el pedido como PAGADO).
ESTADOS_PARA_PREPARAR = ["PENDIENTE", "PAGADO"]

MEDIOS_PAGO_MANUAL = {"EFECTIVO", "TRANSFERENCIA", "MERCADOPAGO", "TARJETA", "CUENTA_CORRIENTE", "OTRO"}
MOTIVO_MINIMO = 5

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(verificar_admin)]
)


# ==========================================
# DASHBOARD
# ==========================================

def filtro_stock_critico():
    """Productos activos a los que se les cargó un stock mínimo (> 0).

    Antes contaba todo producto con stock <= stock_minimo: como el catálogo se
    vende "a pedido" con stock 0 y mínimo 0, daba ~34.500 (todo el catálogo).
    """
    return {"activo": {"$ne": False}, "stock_minimo": {"$gt": 0}}


def es_stock_critico(producto) -> bool:
    try:
        return float(producto.get("stock") or 0) <= float(producto.get("stock_minimo") or 0)
    except (TypeError, ValueError):
        return False


def contar_stock_critico(database) -> int:
    return sum(
        1 for producto in database.productos.find(filtro_stock_critico(), {"stock": 1, "stock_minimo": 1})
        if es_stock_critico(producto)
    )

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
            "estado": {"$in": ESTADOS_PARA_PREPARAR}
        }
    )

    facturacion = 0

    for pedido in db.pedidos.find({"estado_pago": "APROBADO"}, {"total": 1}):

        facturacion += pedido.get("total", 0) or 0

    stock_critico = contar_stock_critico(db)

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

    for pedido in db.pedidos.find().sort("fecha", -1):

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
            "estado": {"$in": ESTADOS_PARA_PREPARAR}
        }
    ):

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            pedido
        )

    return pedidos


# Mismo listado con otro nombre: el panel lo usa para saber si el servidor ya
# incluye los pedidos pagados (si da 404, el panel los suma por su cuenta).
@router.get("/pedidos/para-preparar")
def pedidos_para_preparar():
    return pedidos_pendientes()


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
    ).sort("fecha", -1):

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
    ).sort("fecha", -1):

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
    ).sort("fecha", -1):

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
    pedido_id: str,
    usuario: dict = Depends(verificar_admin)
):
    # Valida el id, que exista y que no esté cancelado ni más adelantado.
    return estado_pedido_service.mover_estado(db, pedido_id, "PREPARANDO", usuario)


@router.put("/pedido/{pedido_id}/despachar")
def despachar_pedido(
    pedido_id: str,
    usuario: dict = Depends(verificar_admin)
):
    return estado_pedido_service.mover_estado(db, pedido_id, "DESPACHADO", usuario)


@router.put("/pedido/{pedido_id}/entregar")
def entregar_pedido(
    pedido_id: str,
    usuario: dict = Depends(verificar_admin)
):
    return estado_pedido_service.mover_estado(db, pedido_id, "ENTREGADO", usuario)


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
        try:
            medios_pago_service.liberar_cuenta_corriente(db, dict(pedido, _id=object_id))
        except Exception:
            pass

    return {
        "ok": True,
        "estado": "CANCELADO"
    }


# ==========================================
# REGISTRAR PAGO MANUAL (WhatsApp, efectivo, transferencia)
# ==========================================

@router.put("/pedido/{pedido_id}/registrar-pago")
def registrar_pago_manual(pedido_id: str, datos: RegistrarPago, usuario: dict = Depends(verificar_admin)):
    if not isinstance(usuario, dict):
        usuario = {}
    medio = datos.medio.strip().upper()
    if medio not in MEDIOS_PAGO_MANUAL:
        raise HTTPException(status_code=400, detail="Medio de pago inválido")
    motivo = (datos.nota or "").strip()
    if len(motivo) < MOTIVO_MINIMO:
        raise HTTPException(
            status_code=400,
            detail="Indicá el motivo o la referencia del pago (mínimo 5 caracteres). Queda registrado en Auditoría.",
        )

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
        ahora = datetime.now(timezone.utc)
        cambios = {
            "estado_pago": "APROBADO",
            "medio_pago": medio,
            "nota_pago": motivo,
            "fecha_pago": ahora,
            "pago_registrado_por": usuario.get("email", ""),
        }
        # Igual que Mercado Pago: un pedido pendiente pasa a PAGADO (si ya está
        # en preparación o más adelante, no se toca su estado logístico).
        if str(pedido.get("estado") or "PENDIENTE").upper() == "PENDIENTE":
            cambios["estado"] = "PAGADO"
        if pedido.get("medio_pago") and pedido.get("medio_pago") != medio:
            cambios["medio_pago_elegido"] = pedido.get("medio_pago")
        if pedido.get("comprobante"):
            cambios["comprobante.estado"] = "APROBADO"
        db.pedidos.update_one(filtro, {"$set": cambios})
        try:
            db.pagos.update_one(
                {"payment_id": f"MANUAL-{pedido_id}"},
                {"$set": {
                    "pedido_id": str(pedido_id),
                    "cliente_email": pedido.get("cliente_email", ""),
                    "payment_id": f"MANUAL-{pedido_id}",
                    "monto": pedido.get("total", 0),
                    "medio_pago": medio,
                    "estado": "APROBADO",
                    "referencia": (datos.referencia or "").strip(),
                    "motivo": motivo,
                    "registrado_por": usuario.get("email", ""),
                    "fecha": ahora,
                }},
                upsert=True,
            )
        except Exception:
            pass
        auditoria_service.registrar(
            db, usuario, "pago", "marcar_pagado", pedido_id,
            {"estado_pago": pedido.get("estado_pago"), "total": pedido.get("total")},
            {"estado_pago": "APROBADO", "total": pedido.get("total"), "medio": medio},
            motivo=motivo, sensible=True,
        )
        try:
            medios_pago_service.liberar_cuenta_corriente(db, dict(pedido, _id=filtro["_id"]))
        except Exception:
            pass

        # Aviso de la venta (admin + comprador); nunca rompe el registro del pago.
        aviso_venta_service.enviar_aviso_venta(db, pedido_id)

    factura = crear_factura(pedido_id)
    return {
        "ok": True,
        "mensaje": "Pago registrado",
        "numero_factura": (factura or {}).get("numero"),
    }


# ==========================================
# DEVOLUCIÓN DE UN PEDIDO PAGADO (QA 29/12)
# ==========================================
# Antes no había forma de anular un pedido ya cobrado: "Cancelar" responde 409
# para pedidos pagados. Esta ruta registra la devolución del dinero que el
# admin YA hizo por fuera (Mercado Pago, banco o efectivo): no mueve dinero.

class DevolverPedido(BaseModel):
    motivo: str = Field(default="", max_length=500)
    # True: las unidades vuelven al stock (mercadería devuelta o nunca entregada).
    # False: no se tocan (por ejemplo, producto dañado que no vuelve a la venta).
    devolver_stock: bool = True
    medio_reembolso: str = Field(default="", max_length=40)
    referencia: str = Field(default="", max_length=120)


@router.put("/pedido/{pedido_id}/devolver")
def devolver_pedido(pedido_id: str, datos: DevolverPedido, usuario: dict = Depends(verificar_admin)):
    if not isinstance(usuario, dict):
        usuario = {}
    motivo = (datos.motivo or "").strip()
    if len(motivo) < MOTIVO_MINIMO:
        raise HTTPException(
            status_code=400,
            detail="Indicá el motivo de la devolución (mínimo 5 caracteres). Queda registrado en Auditoría.",
        )
    try:
        object_id = ObjectId(pedido_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Pedido inválido")

    pedido = db.pedidos.find_one({"_id": object_id})
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    if pedido.get("estado_pago") == "DEVUELTO":
        return {"ok": True, "estado": pedido.get("estado"), "estado_pago": "DEVUELTO", "ya_devuelto": True}
    if pedido.get("estado_pago") != "APROBADO":
        raise HTTPException(
            status_code=409,
            detail="El pedido no está pagado: usá \"Cancelar\" para anularlo.",
        )

    ahora = datetime.now(timezone.utc)
    devolucion = {
        "motivo": motivo,
        "fecha": ahora,
        "por": usuario.get("email", ""),
        "monto": pedido.get("total", 0),
        "medio_pago_original": pedido.get("medio_pago", ""),
        "medio_reembolso": (datos.medio_reembolso or "").strip().upper(),
        "referencia": (datos.referencia or "").strip(),
        "stock_devuelto": bool(datos.devolver_stock),
        "estado_anterior": pedido.get("estado"),
    }
    resultado = db.pedidos.update_one(
        {"_id": object_id, "estado_pago": "APROBADO"},
        {"$set": {"estado": "CANCELADO", "estado_pago": "DEVUELTO", "devolucion": devolucion}},
    )
    if not getattr(resultado, "modified_count", 0):
        raise HTTPException(status_code=409, detail="El pedido cambió mientras se procesaba. Recargá y volvé a intentar.")

    if datos.devolver_stock:
        devolver_stock_pedido(pedido_id)
    else:
        # Marca el stock como ya resuelto para que una cancelación posterior
        # no sume unidades que no volvieron.
        db.pedidos.update_one({"_id": object_id}, {"$set": {"stock_devuelto": True}})

    try:
        db.pagos.update_many(
            {"pedido_id": str(pedido_id), "estado": "APROBADO"},
            {"$set": {"devuelto": True, "fecha_devolucion": ahora}},
        )
    except Exception:
        pass

    auditoria_service.registrar(
        db, usuario, "pago", "devolver", pedido_id,
        {"estado": pedido.get("estado"), "estado_pago": "APROBADO", "total": pedido.get("total")},
        {"estado": "CANCELADO", "estado_pago": "DEVUELTO", "devolver_stock": bool(datos.devolver_stock)},
        motivo=motivo, sensible=True,
    )

    avisos = []
    if str(pedido.get("medio_pago", "")).upper() == "MERCADOPAGO" or pedido.get("payment_id"):
        avisos.append("Este registro no devuelve el dinero en Mercado Pago: hacelo desde tu cuenta de Mercado Pago.")
    factura = None
    try:
        factura = db.facturas.find_one({"pedido_id": str(pedido_id)})
    except Exception:
        factura = None
    if isinstance(factura, dict) and factura.get("cae"):
        avisos.append("El pedido tiene factura ARCA con CAE: corresponde emitir una nota de crédito.")
    return {"ok": True, "estado": "CANCELADO", "estado_pago": "DEVUELTO", "avisos": avisos}
