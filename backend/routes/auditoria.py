"""Etapa 3: consulta de la auditoría interna (solo administradores)."""

import re
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query

from database.mongodb import db
from services.security_service import verificar_admin

router = APIRouter(prefix="/auditoria", tags=["Auditoría"], dependencies=[Depends(verificar_admin)])


@router.get("/")
def listar_auditoria(entidad: str | None = None, usuario: str | None = None, referencia: str | None = None,
                     desde: date | None = None, hasta: date | None = None,
                     limite: int = Query(default=100, ge=1, le=500), saltar: int = Query(default=0, ge=0)):
    filtro: dict = {}
    if entidad:
        filtro["entidad"] = entidad
    if usuario:
        filtro["usuario"] = {"$regex": re.escape(usuario), "$options": "i"}
    if referencia:
        filtro["referencia"] = {"$regex": re.escape(referencia), "$options": "i"}
    if desde or hasta:
        rango = {}
        if desde:
            rango["$gte"] = datetime.combine(desde, time())
        if hasta:
            rango["$lt"] = datetime.combine(hasta + timedelta(days=1), time())
        filtro["fecha"] = rango
    filas = []
    for fila in db.auditoria.find(filtro).sort("fecha", -1).skip(saltar).limit(limite):
        fila["_id"] = str(fila["_id"])
        if isinstance(fila.get("fecha"), datetime):
            fila["fecha"] = fila["fecha"].isoformat()
        filas.append(fila)
    return {"filas": filas, "total": db.auditoria.count_documents(filtro), "saltar": saltar, "limite": limite}
