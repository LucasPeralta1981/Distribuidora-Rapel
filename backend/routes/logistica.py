"""Logística por proveedor: plazos de entrega para la tienda y flete por bulto (interno).

- ``GET /logistica/publica``: feriados que usa la tienda para calcular "llega
  hoy / mañana" (sin datos internos: nada de flete ni ciudades).
- ``GET /logistica/admin``: configuración completa para el panel (incluye el
  flete por bulto, sólo para el administrador) y los proveedores que aparecen
  en los productos, con cantidad, para sumar uno nuevo.
- ``PUT /logistica/admin``: guarda la configuración (queda en Auditoría).

Mientras no se guarde nada, se usan los valores por defecto de
``services/entrega_service.py`` (no se escribe en la base al leer).
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database.mongodb import db
from services import auditoria_service, catalogo_service, entrega_service
from services.security_service import verificar_admin

router = APIRouter(prefix="/logistica", tags=["Logística"])


class ProveedorLogistica(BaseModel):
    proveedor: str = Field(min_length=2, max_length=80)
    alias: list[str] = Field(default_factory=list, max_length=10)
    ciudad: str = Field(default="", max_length=80)
    hora_corte: str = Field(default="", max_length=8)
    plazo: str = Field(max_length=20)
    texto_cliente: str = Field(default="", max_length=80)
    flete_bulto: float = Field(default=0, ge=0)
    notas: str = Field(default="", max_length=500)


class ConfigLogistica(BaseModel):
    proveedores: list[ProveedorLogistica] = Field(default_factory=list, max_length=100)
    feriados_extra: list[str] = Field(default_factory=list, max_length=60)


@router.get("/publica")
def logistica_publica():
    config = entrega_service.obtener_config(db)
    return {"feriados": entrega_service.feriados(config), "zona_horaria": "America/Argentina/Buenos_Aires"}


@router.get("/admin")
def logistica_admin(_: dict = Depends(verificar_admin)):
    config = entrega_service.obtener_config(db)
    proveedores_productos = catalogo_service.contar_por(
        db.productos, catalogo_service.armar_filtro({"estado": "todos"}, admin=True), "proveedor"
    )
    for fila in proveedores_productos:
        entrada = entrega_service.buscar_proveedor(config, fila["valor"])
        fila["configurado"] = entrada["proveedor"] if entrada else ""
    actualizado = config.get("actualizado_en")
    return {
        "proveedores": config["proveedores"],
        "feriados_extra": config.get("feriados_extra") or [],
        "feriados_nacionales": list(entrega_service.FERIADOS_NACIONALES),
        "guardada": config.get("guardada", False),
        "actualizado_en": actualizado.isoformat() if hasattr(actualizado, "isoformat") else actualizado,
        "plazos": [{"valor": k, "texto": v} for k, v in entrega_service.ETIQUETAS_PLAZO.items()],
        "proveedores_productos": proveedores_productos,
    }


@router.put("/admin")
def guardar_logistica(datos: ConfigLogistica, usuario: dict = Depends(verificar_admin)):
    try:
        limpia = entrega_service.limpiar_config(datos.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    anterior = entrega_service.obtener_config(db)
    documento = dict(limpia)
    documento["actualizado_en"] = datetime.now(timezone.utc)
    documento["actualizado_por"] = (usuario or {}).get("email", "")
    db.configuracion.update_one({"_id": entrega_service.ID_LOGISTICA}, {"$set": documento}, upsert=True)
    auditoria_service.registrar(
        db, usuario, "logistica", "guardar", entrega_service.ID_LOGISTICA,
        {"proveedores": anterior.get("proveedores"), "feriados_extra": anterior.get("feriados_extra")},
        limpia,
    )
    return {"ok": True, **limpia}
