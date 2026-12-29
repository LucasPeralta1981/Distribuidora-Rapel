from typing import Literal

from fastapi import APIRouter, Depends
from fastapi import HTTPException
from pydantic import BaseModel, Field

from fastapi.responses import Response

from bson import ObjectId

from database.mongodb import db

from services.pdf_service import (
    generar_factura_electronica_pdf,
    generar_factura_pdf
)
from services import arca_service, factura_electronica_service
from services.arca_service import ArcaDatosInvalidos, ArcaError, ArcaSinRespuesta
from services.factura_electronica_service import (
    ArcaNoConfigurado,
    EmisionEnCurso,
    PedidoNoFacturable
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

    if factura.get("cae"):
        # Factura electrónica de ARCA: con CAE y QR.
        pdf = generar_factura_electronica_pdf(factura, pedido)
        nombre = f"factura_{factura.get('letra', '')}_{factura.get('numero_fiscal', factura['numero'])}.pdf"
    else:
        pdf = generar_factura_pdf(

            factura,

            pedido
        )
        nombre = f"factura_{factura['numero']}.pdf"

    return Response(

        content=pdf,

        media_type=
        "application/pdf",

        headers={
            "Content-Disposition":
            f"attachment; filename={nombre}"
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


# ==========================================
# FACTURA ELECTRÓNICA ARCA (CAE) - ADMIN
# ==========================================
# Sin certificado configurado todo queda apagado: /arca/estado responde
# "Falta configurar ARCA" y emitir devuelve 503.

class EmitirFacturaArca(BaseModel):

    condicion_iva_receptor: Literal[
        "CONSUMIDOR_FINAL",
        "RESPONSABLE_INSCRIPTO",
        "MONOTRIBUTO",
        "EXENTO",
        "NO_CATEGORIZADO",
        "MONOTRIBUTO_SOCIAL",
        "NO_ALCANZADO",
        "MONOTRIBUTO_PROMOVIDO",
    ] = "CONSUMIDOR_FINAL"

    doc_tipo: Literal["CUIT", "CUIL", "DNI", "SIN_IDENTIFICAR"] = "SIN_IDENTIFICAR"

    doc_nro: str = Field(default="", max_length=20)

    nombre: str = Field(default="", max_length=200)

    domicilio: str = Field(default="", max_length=300)


def _error_arca(error: ArcaError):
    if isinstance(error, ArcaNoConfigurado):
        return HTTPException(status_code=503, detail=arca_service.MENSAJE_SIN_CONFIGURAR)
    if isinstance(error, PedidoNoFacturable):
        codigo = 404 if "no encontrado" in error.mensaje.lower() else (400 if "inválido" in error.mensaje.lower() else 409)
        return HTTPException(status_code=codigo, detail=error.mensaje)
    if isinstance(error, EmisionEnCurso):
        return HTTPException(status_code=409, detail=error.mensaje)
    if isinstance(error, ArcaSinRespuesta):
        return HTTPException(status_code=504, detail=error.mensaje)
    if isinstance(error, ArcaDatosInvalidos):
        return HTTPException(status_code=400, detail=error.mensaje)
    if error.errores or error.observaciones:
        # ARCA rechazó el comprobante: el detalle trae los códigos y motivos.
        return HTTPException(status_code=422, detail=error.mensaje)
    return HTTPException(status_code=502, detail=error.mensaje)


@router.get("/arca/estado")
def estado_arca(_: dict = Depends(verificar_admin)):

    return arca_service.estado_publico()


@router.get("/arca/pedido/{pedido_id}")
def previa_factura_arca(
    pedido_id: str,
    _: dict = Depends(verificar_admin)
):

    try:
        return factura_electronica_service.previa(pedido_id)
    except ArcaError as error:
        raise _error_arca(error)


@router.post("/arca/emitir/{pedido_id}")
def emitir_factura_arca(
    pedido_id: str,
    datos: EmitirFacturaArca,
    usuario: dict = Depends(verificar_admin)
):

    try:
        return factura_electronica_service.emitir(
            pedido_id,
            datos.model_dump(),
            usuario
        )
    except ArcaError as error:
        raise _error_arca(error)
