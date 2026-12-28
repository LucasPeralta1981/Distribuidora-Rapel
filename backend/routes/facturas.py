from fastapi import APIRouter, Depends
from fastapi import HTTPException

from fastapi.responses import Response

from bson import ObjectId

from database.mongodb import db

from services.pdf_service import (
    generar_factura_pdf
)

from services.factura_service import (
    LEYENDA_NO_FISCAL,
    crear_factura
)
from services.security_service import (
    obtener_usuario_actual,
    verificar_admin,
    verificar_propietario_o_admin
)

router = APIRouter(
    prefix="/facturas",
    tags=["Facturas"]
)


# ==========================================
# LISTAR FACTURAS
# ==========================================

@router.get("/", dependencies=[Depends(verificar_admin)])
def listar_facturas():

    facturas = []

    for factura in db.facturas.find():

        factura["_id"] = str(
            factura["_id"]
        )

        facturas.append(
            factura
        )

    return facturas


# ==========================================
# FACTURA POR PEDIDO
# ==========================================

@router.get("/pedido/{pedido_id}")
def factura_por_pedido(
    pedido_id: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    try:
        pedido = db.pedidos.find_one({"_id": ObjectId(pedido_id)})
    except Exception:
        raise HTTPException(status_code=400, detail="Pedido inválido")

    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    verificar_propietario_o_admin(
        pedido.get("cliente_email", ""),
        usuario
    )

    factura = db.facturas.find_one(
        {
            "pedido_id":
            pedido_id
        }
    )

    if not factura:

        raise HTTPException(
            status_code=404,
            detail="Factura no encontrada"
        )

    factura["_id"] = str(
        factura["_id"]
    )

    return factura


# ==========================================
# DESCARGAR PDF
# ==========================================

@router.get(
    "/pdf/{pedido_id}"
)
def descargar_pdf(
    pedido_id: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    factura = db.facturas.find_one(
        {
            "pedido_id":
            pedido_id
        }
    )

    if not factura:

        raise HTTPException(
            status_code=404,
            detail="Factura no encontrada"
        )

    try:

        pedido = db.pedidos.find_one(
            {
                "_id":
                ObjectId(
                    pedido_id
                )
            }
        )

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="Pedido inválido"
        )

    if not pedido:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    verificar_propietario_o_admin(
        pedido.get("cliente_email", ""),
        usuario
    )

    pdf = generar_factura_pdf(

        factura,

        pedido
    )

    return Response(

        content=pdf,

        media_type=
        "application/pdf",

        headers={
            "Content-Disposition":
            f"attachment; filename=factura_{factura['numero']}.pdf"
        }
    )
    # ==========================================
# GENERAR FACTURA MANUAL
# ==========================================

@router.post(
    "/generar/{pedido_id}"
)
def generar_factura_manual(
    pedido_id: str,
    _: dict = Depends(verificar_admin)
):

    try:
        pedido = db.pedidos.find_one({"_id": ObjectId(pedido_id)})
    except Exception:
        raise HTTPException(status_code=400, detail="Pedido inválido")

    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    if pedido.get("estado_pago") != "APROBADO":
        raise HTTPException(
            status_code=409,
            detail="Solo se puede facturar un pedido con pago aprobado"
        )

    factura = crear_factura(
        pedido_id
    )

    if not factura:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    if "_id" in factura:

        factura["_id"] = str(
            factura["_id"]
        )

    return factura


# ==========================================
# COMPROBANTE (FORMATO PRESUPUESTO) - ADMIN
# ==========================================
# Genera (o devuelve si ya existe) el comprobante de un pedido no cancelado.
# No tiene CAE: se marca "Comprobante no válido como factura" hasta integrar ARCA.

@router.post("/comprobante/{pedido_id}")
def generar_comprobante(
    pedido_id: str,
    _: dict = Depends(verificar_admin)
):

    try:
        pedido = db.pedidos.find_one({"_id": ObjectId(pedido_id)})
    except Exception:
        raise HTTPException(status_code=400, detail="Pedido inválido")

    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    if pedido.get("estado") == "CANCELADO":
        raise HTTPException(
            status_code=409,
            detail="No se puede emitir un comprobante de un pedido cancelado"
        )

    factura = crear_factura(pedido_id, exigir_pago=False)
    if not factura:
        raise HTTPException(status_code=409, detail="No se pudo generar el comprobante")

    factura = dict(factura)
    if "_id" in factura:
        factura["_id"] = str(factura["_id"])
    factura.setdefault("valida_fiscal", False)
    factura.setdefault("leyenda", LEYENDA_NO_FISCAL)
    return factura
