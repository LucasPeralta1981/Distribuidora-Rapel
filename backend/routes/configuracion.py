"""Configuración pública de la tienda (documento único en ``configuracion``).

Por ahora guarda el botón flotante de WhatsApp: si está activo, el número y
el mensaje prellenado. La tienda lee ``GET /configuracion/publica`` sin
iniciar sesión y el administrador lo cambia con ``PATCH /configuracion/``.
"""

import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database.mongodb import db
from services.security_service import verificar_admin


router = APIRouter(
    prefix="/configuracion",
    tags=["Configuración"]
)

# La colección también guarda el documento "bootstrap_admin"; este es otro.
ID_CONFIGURACION = "tienda"

VALORES_POR_DEFECTO = {
    "whatsapp_activo": True,
    "whatsapp_numero": "5492494318727",
    "whatsapp_mensaje": "Hola, quiero hacer una consulta",
}

CAMPOS_PUBLICOS = tuple(VALORES_POR_DEFECTO)


class ActualizarConfiguracion(BaseModel):
    whatsapp_activo: Optional[bool] = None
    whatsapp_numero: Optional[str] = Field(default=None, max_length=30)
    whatsapp_mensaje: Optional[str] = Field(default=None, max_length=300)


def normalizar_numero(numero: str) -> str:
    """Deja sólo dígitos y valida un largo razonable para wa.me (con código de país)."""
    digitos = re.sub(r"\D", "", numero or "")
    if not 8 <= len(digitos) <= 15:
        raise HTTPException(
            status_code=400,
            detail="El número de WhatsApp debe tener entre 8 y 15 dígitos, con código de país (ej.: 5492494318727).",
        )
    return digitos


def configuracion_actual() -> dict:
    documento = db.configuracion.find_one({"_id": ID_CONFIGURACION}) or {}
    resultado = dict(VALORES_POR_DEFECTO)
    for campo in CAMPOS_PUBLICOS:
        if documento.get(campo) is not None:
            resultado[campo] = documento[campo]
    return resultado


@router.get("/publica")
def obtener_configuracion_publica():
    return configuracion_actual()


@router.get("/")
def obtener_configuracion_admin(_: dict = Depends(verificar_admin)):
    return configuracion_actual()


@router.patch("/")
def actualizar_configuracion(
    datos: ActualizarConfiguracion,
    usuario: dict = Depends(verificar_admin)
):
    cambios = {}
    enviados = datos.model_fields_set

    if "whatsapp_activo" in enviados and datos.whatsapp_activo is not None:
        cambios["whatsapp_activo"] = bool(datos.whatsapp_activo)

    if "whatsapp_numero" in enviados and datos.whatsapp_numero is not None:
        cambios["whatsapp_numero"] = normalizar_numero(datos.whatsapp_numero)

    if "whatsapp_mensaje" in enviados and datos.whatsapp_mensaje is not None:
        mensaje = datos.whatsapp_mensaje.strip()
        if not mensaje:
            raise HTTPException(status_code=400, detail="El mensaje de WhatsApp no puede quedar vacío.")
        cambios["whatsapp_mensaje"] = mensaje

    if not cambios:
        raise HTTPException(status_code=400, detail="No se envió ningún cambio.")

    cambios["actualizado"] = datetime.now(timezone.utc)
    cambios["actualizado_por"] = usuario.get("email", "")
    db.configuracion.update_one(
        {"_id": ID_CONFIGURACION},
        {"$set": cambios},
        upsert=True,
    )
    return {"ok": True, "configuracion": configuracion_actual()}
