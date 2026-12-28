"""Etapa 2: sincronización de disponibilidad y precio con proveedores (admin)."""

from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from database.mongodb import db
from services import auditoria_service
from services.security_service import verificar_admin
from services.sincronizacion import CONECTORES, crear_conector
from services.sincronizacion.motor import (
    CONFIG_ID,
    ejecutar_corrida,
    iniciar_corrida,
    leer_configuracion,
)

router = APIRouter(
    prefix="/sincronizacion",
    tags=["Sincronización con proveedores"],
    dependencies=[Depends(verificar_admin)],
)


class ConfigSincronizacion(BaseModel):
    actualizar_precios_automaticamente: bool | None = None
    umbral_diferencia_pct: float | None = Field(default=None, ge=0, le=100)


def _serializar(corrida: dict) -> dict:
    resultado = dict(corrida)
    resultado["_id"] = str(resultado["_id"])
    for clave in ("inicio", "fin"):
        if isinstance(resultado.get(clave), datetime):
            resultado[clave] = resultado[clave].isoformat()
    return resultado


@router.get("/estado")
def estado_sincronizacion(limite: int = Query(default=10, ge=1, le=50)):
    conectores = []
    for nombre in CONECTORES:
        conector = crear_conector(nombre)
        conectores.append({
            "nombre": nombre,
            "descripcion": getattr(conector, "descripcion", ""),
            "habilitado": conector.habilitado(),
            "motivo": conector.motivo_deshabilitado(),
            "proveedores_vinculados": db.proveedores.count_documents({"conector": nombre, "activo": {"$ne": False}}),
        })
    corridas = [_serializar(c) for c in db.sincronizaciones.find().sort("inicio", -1).limit(limite)]
    diferencias = db.ofertas_proveedor.count_documents({"sync.diferencia_pendiente": True, "activo": {"$ne": False}})
    return {
        "conectores": conectores,
        "configuracion": leer_configuracion(db),
        "corridas": corridas,
        "diferencias_pendientes": diferencias,
    }


def _correr_en_segundo_plano(corrida_id: str, nombre: str):
    conector = crear_conector(nombre)
    ejecutar_corrida(db, corrida_id, conector)


@router.post("/ejecutar", status_code=202)
def sincronizar_ahora(background_tasks: BackgroundTasks, conector: str = "impotools",
                      usuario: dict = Depends(verificar_admin)):
    instancia = crear_conector(conector)
    if instancia is None:
        raise HTTPException(status_code=404, detail="Conector desconocido")
    if not instancia.habilitado():
        raise HTTPException(status_code=409, detail=instancia.motivo_deshabilitado())
    email = usuario.get("email", "") if isinstance(usuario, dict) else ""
    corrida_id = iniciar_corrida(db, instancia.nombre, email)
    if corrida_id is None:
        raise HTTPException(status_code=409, detail="Ya hay una sincronización en curso.")
    background_tasks.add_task(_correr_en_segundo_plano, corrida_id, instancia.nombre)
    return {"ok": True, "corrida_id": corrida_id, "estado": "EN_CURSO"}


@router.put("/configuracion")
def guardar_configuracion(datos: ConfigSincronizacion, usuario: dict = Depends(verificar_admin)):
    cambios = datos.model_dump(exclude_none=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar")
    antes = leer_configuracion(db)
    db.configuracion.update_one({"_id": CONFIG_ID}, {"$set": cambios}, upsert=True)
    auditoria_service.registrar(db, usuario, "sincronizacion", "configuracion", CONFIG_ID,
                                antes, {**antes, **cambios})
    return {"ok": True, "configuracion": leer_configuracion(db)}


@router.post("/ofertas/{oferta_id}/revisada")
def marcar_diferencia_revisada(oferta_id: str, usuario: dict = Depends(verificar_admin)):
    from bson import ObjectId
    try:
        identificador = ObjectId(oferta_id)
    except Exception as error:
        raise HTTPException(status_code=400, detail="Oferta inválida") from error
    resultado = db.ofertas_proveedor.update_one(
        {"_id": identificador}, {"$set": {"sync.diferencia_pendiente": False}}
    )
    if resultado.matched_count == 0:
        raise HTTPException(status_code=404, detail="Oferta no encontrada")
    auditoria_service.registrar(db, usuario, "oferta_proveedor", "diferencia_revisada", oferta_id)
    return {"ok": True}


@router.get("/diferencias")
def diferencias_pendientes(limite: int = Query(default=100, ge=1, le=500)):
    resultado = []
    for oferta in db.ofertas_proveedor.find(
        {"sync.diferencia_pendiente": True, "activo": {"$ne": False}}
    ).limit(limite):
        oferta["_id"] = str(oferta["_id"])
        sync = oferta.get("sync") or {}
        if isinstance(sync.get("fecha"), datetime):
            sync["fecha"] = sync["fecha"].isoformat()
        for clave in ("creado_en", "actualizado_en"):
            if isinstance(oferta.get(clave), datetime):
                oferta[clave] = oferta[clave].isoformat()
        resultado.append(oferta)
    return resultado
