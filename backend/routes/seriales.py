"""Etapa 2: números de serie por unidad vendida (garantías y fallas)."""

import re
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services import auditoria_service
from services.security_service import verificar_admin

router = APIRouter(
    prefix="/seriales",
    tags=["Seriales"],
    dependencies=[Depends(verificar_admin)],
)

ESTADOS_SERIAL = {"VENDIDO", "EN_GARANTIA", "FALLA_REPORTADA", "REEMPLAZADO"}


class RegistrarSeriales(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    pedido_id: str = Field(min_length=1, max_length=40)
    producto_codigo: str = Field(min_length=1, max_length=80)
    seriales: list[str] = Field(min_length=1, max_length=200)
    garantia_meses: int | None = Field(default=None, ge=0, le=120)
    nota: str = Field(default="", max_length=500)


class CambioEstadoSerial(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    estado: str = Field(min_length=1, max_length=30)
    nota: str = Field(default="", max_length=1000)
    serial_reemplazo: str | None = Field(default=None, max_length=120)


def normalizar_serial(valor: str) -> str:
    return re.sub(r"\s+", "", str(valor or "")).upper()


def _serializar(documento: dict) -> dict:
    resultado = dict(documento)
    resultado["_id"] = str(resultado["_id"])
    for clave, valor in list(resultado.items()):
        if isinstance(valor, datetime):
            resultado[clave] = valor.isoformat()
    resultado["historial"] = [
        {**h, "fecha": h["fecha"].isoformat() if isinstance(h.get("fecha"), datetime) else h.get("fecha")}
        for h in resultado.get("historial", [])
    ]
    return resultado


def _estado(valor: str) -> str:
    estado = valor.strip().upper().replace(" ", "_")
    if estado not in ESTADOS_SERIAL:
        raise HTTPException(status_code=400, detail="Estado inválido (VENDIDO, EN_GARANTIA, FALLA_REPORTADA, REEMPLAZADO).")
    return estado


@router.post("/", status_code=201)
def registrar_seriales(datos: RegistrarSeriales, usuario: dict = Depends(verificar_admin)):
    try:
        pedido = db.pedidos.find_one({"_id": ObjectId(datos.pedido_id)})
    except Exception as error:
        raise HTTPException(status_code=400, detail="Pedido inválido") from error
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    linea = next((i for i in pedido.get("items", []) if i.get("codigo") == datos.producto_codigo), None)
    if not linea:
        raise HTTPException(status_code=400, detail="Ese producto no está en el pedido.")

    seriales = []
    for crudo in datos.seriales:
        serial = normalizar_serial(crudo)
        if serial and serial not in seriales:
            seriales.append(serial)
    if not seriales:
        raise HTTPException(status_code=400, detail="Ingresá al menos un número de serie.")

    ya_cargados = db.seriales.count_documents({
        "pedido_id": datos.pedido_id, "producto_codigo": datos.producto_codigo,
    })
    cantidad = int(linea.get("cantidad") or 0)
    if ya_cargados + len(seriales) > cantidad:
        raise HTTPException(
            status_code=400,
            detail=f"La línea tiene {cantidad} unidad(es) y ya hay {ya_cargados} serie(s) cargada(s).",
        )
    repetidos = [
        s["serial"] for s in db.seriales.find(
            {"serial": {"$in": seriales}, "producto_codigo": datos.producto_codigo}, {"serial": 1}
        )
    ]
    if repetidos:
        raise HTTPException(status_code=409, detail=f"Ya registrados para este producto: {', '.join(repetidos[:10])}")

    ahora = datetime.now(timezone.utc)
    fecha_venta = pedido.get("fecha_pago") or pedido.get("fecha") or ahora
    documentos = [{
        "serial": serial,
        "producto_codigo": datos.producto_codigo,
        "producto_nombre": linea.get("nombre", ""),
        "pedido_id": datos.pedido_id,
        "cliente_email": pedido.get("cliente_email", ""),
        "cliente_nombre": pedido.get("nombre_facturacion") or "",
        "fecha_venta": fecha_venta,
        "garantia_meses": datos.garantia_meses,
        "estado": "VENDIDO",
        "historial": [{"fecha": ahora, "estado": "VENDIDO", "nota": datos.nota, "usuario": usuario.get("email", "") if isinstance(usuario, dict) else ""}],
        "creado_en": ahora,
    } for serial in seriales]
    db.seriales.insert_many(documentos)
    auditoria_service.registrar(db, usuario, "serial", "registrar", datos.pedido_id, None,
                                {"producto": datos.producto_codigo, "seriales": seriales})
    return {"ok": True, "registrados": len(documentos)}


@router.get("/buscar")
def buscar_seriales(q: str = Query(min_length=2, max_length=120), limite: int = Query(default=50, ge=1, le=200)):
    texto = q.strip()
    patron = {"$regex": re.escape(normalizar_serial(texto)), "$options": "i"}
    libre = {"$regex": re.escape(texto), "$options": "i"}
    filtro = {"$or": [
        {"serial": patron},
        {"cliente_email": libre},
        {"pedido_id": texto},
        {"producto_codigo": libre},
    ]}
    return [_serializar(s) for s in db.seriales.find(filtro).sort("fecha_venta", -1).limit(limite)]


@router.get("/pedido/{pedido_id}")
def seriales_del_pedido(pedido_id: str):
    return [_serializar(s) for s in db.seriales.find({"pedido_id": pedido_id})]


@router.patch("/{serial_id}/estado")
def cambiar_estado_serial(serial_id: str, datos: CambioEstadoSerial, usuario: dict = Depends(verificar_admin)):
    try:
        identificador = ObjectId(serial_id)
    except Exception as error:
        raise HTTPException(status_code=400, detail="Serie inválida") from error
    antes = db.seriales.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Número de serie no encontrado")
    estado = _estado(datos.estado)
    entrada = {
        "fecha": datetime.now(timezone.utc),
        "estado": estado,
        "nota": datos.nota,
        "usuario": usuario.get("email", "") if isinstance(usuario, dict) else "",
    }
    cambios = {"estado": estado}
    if datos.serial_reemplazo:
        entrada["serial_reemplazo"] = normalizar_serial(datos.serial_reemplazo)
        cambios["serial_reemplazo"] = entrada["serial_reemplazo"]
    db.seriales.update_one({"_id": identificador}, {"$set": cambios, "$push": {"historial": entrada}})
    auditoria_service.registrar(db, usuario, "serial", "estado", antes.get("serial"),
                                {"estado": antes.get("estado")}, {"estado": estado, "nota": datos.nota})
    return {"ok": True, "estado": estado}
