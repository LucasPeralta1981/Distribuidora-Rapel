"""Registro de actividad propio (sin rastreadores de terceros).

Se guarda solo si REGISTRO_ACTIVIDAD=1 en el servidor; si falta, el endpoint
público responde OK sin escribir nada. El resumen es solo para administradores.
"""

import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials

from database.mongodb import db
from services.security_service import _resolver_usuario, verificar_admin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/actividad", tags=["Actividad"])

TIPOS = {
    "visita",           # vista de página
    "vista_producto",   # ficha de producto
    "busqueda",         # término buscado
    "click_whatsapp",   # botón de WhatsApp
    "consulta",         # consulta por un producto "solo consulta"
    "agregar_carrito",  # agregado al carrito
}
TIPOS_CONSULTA = ("click_whatsapp", "consulta")
PATRON_SESION = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
MAX_EVENTOS_POR_MINUTO = 120

_eventos_por_sesion: dict[str, list[float]] = {}
_candado = threading.Lock()


def registro_habilitado() -> bool:
    return os.getenv("REGISTRO_ACTIVIDAD", "").strip().lower() in ("1", "true", "si", "sí", "on")


def _ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _texto(valor, maximo):
    if not isinstance(valor, str):
        return None
    limpio = " ".join(valor.split())[:maximo]
    return limpio or None


def _limite_superado(sesion: str) -> bool:
    ahora = time.monotonic()
    with _candado:
        recientes = [t for t in _eventos_por_sesion.get(sesion, []) if ahora - t < 60]
        superado = len(recientes) >= MAX_EVENTOS_POR_MINUTO
        if not superado:
            recientes.append(ahora)
        _eventos_por_sesion[sesion] = recientes
        if len(_eventos_por_sesion) > 20000:
            _eventos_por_sesion.clear()
        return superado


def _email_opcional(request: Request):
    autorizacion = request.headers.get("authorization", "")
    if not autorizacion.lower().startswith("bearer "):
        return None
    try:
        usuario = _resolver_usuario(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=autorizacion[7:].strip())
        )
        return usuario.get("email") or None
    except Exception:
        return None


def normalizar_evento(datos: dict):
    """Valida y recorta un evento recibido. Devuelve None si no es válido."""
    if not isinstance(datos, dict):
        return None
    tipo = datos.get("tipo")
    sesion = datos.get("session_id")
    if tipo not in TIPOS or not isinstance(sesion, str) or not PATRON_SESION.match(sesion):
        return None
    evento = {"tipo": tipo, "session_id": sesion}
    ruta = _texto(datos.get("ruta"), 200)
    if ruta and ruta.startswith("/"):
        evento["ruta"] = ruta.split("?")[0]
    producto = _texto(datos.get("producto"), 80)
    if producto:
        evento["producto"] = producto
    if tipo == "busqueda":
        termino = _texto(datos.get("termino"), 100)
        if not termino:
            return None
        evento["termino"] = termino.lower()
    return evento


@router.post("", status_code=202)
@router.post("/", status_code=202, include_in_schema=False)
async def registrar_evento(request: Request):
    if not registro_habilitado():
        return {"ok": True, "registrado": False}
    try:
        cuerpo = await request.body()
        if len(cuerpo) > 4096:
            return {"ok": True, "registrado": False}
        evento = normalizar_evento(json.loads(cuerpo or b"{}"))
    except Exception:
        evento = None
    if not evento or _limite_superado(evento["session_id"]):
        return {"ok": True, "registrado": False}

    evento["fecha"] = _ahora()
    evento["cliente_email"] = _email_opcional(request)
    try:
        db.actividad.insert_one(evento)
    except Exception:
        logger.exception("No se pudo guardar un evento de actividad.")
        return {"ok": True, "registrado": False}
    return {"ok": True, "registrado": True}


@router.get("/resumen")
def resumen_actividad(
    dias: int = Query(30, ge=1, le=365),
    _: dict = Depends(verificar_admin),
):
    desde = _ahora() - timedelta(days=dias)
    filtro = {"fecha": {"$gte": desde}}

    por_dia_crudo = list(db.actividad.aggregate([
        {"$match": filtro},
        {"$group": {
            "_id": {
                "dia": {"$dateToString": {"format": "%Y-%m-%d", "date": "$fecha",
                                          "timezone": "America/Argentina/Buenos_Aires"}},
                "tipo": "$tipo",
            },
            "cantidad": {"$sum": 1},
            "sesiones": {"$addToSet": "$session_id"},
        }},
    ]))
    dias_map: dict[str, dict] = {}
    for fila in por_dia_crudo:
        dia = fila["_id"]["dia"]
        entrada = dias_map.setdefault(dia, {"dia": dia, "sesiones": set(), **{t: 0 for t in TIPOS}})
        entrada[fila["_id"]["tipo"]] = fila.get("cantidad", 0)
        entrada["sesiones"].update(fila.get("sesiones", []))
    por_dia = []
    todas_sesiones = set()
    for dia in sorted(dias_map, reverse=True):
        entrada = dias_map[dia]
        sesiones = entrada.pop("sesiones")
        todas_sesiones.update(sesiones)
        entrada["visitantes"] = len(sesiones)
        por_dia.append(entrada)

    def top(match, campo, limite=10):
        return [
            {campo: fila["_id"], "cantidad": fila["cantidad"]}
            for fila in db.actividad.aggregate([
                {"$match": {**filtro, **match, campo: {"$ne": None}}},
                {"$group": {"_id": f"${campo}", "cantidad": {"$sum": 1}}},
                {"$sort": {"cantidad": -1}},
                {"$limit": limite},
            ])
            if fila.get("_id")
        ]

    top_productos = top({"tipo": "vista_producto"}, "producto")
    top_busquedas = top({"tipo": "busqueda"}, "termino")
    consultas_por_producto = top({"tipo": {"$in": list(TIPOS_CONSULTA)}}, "producto")

    codigos = {f["producto"] for f in top_productos + consultas_por_producto}
    nombres = {}
    if codigos:
        for p in db.productos.find({"codigo": {"$in": list(codigos)}}, {"codigo": 1, "nombre": 1}):
            nombres[p.get("codigo")] = p.get("nombre", "")
    for fila in top_productos + consultas_por_producto:
        fila["nombre"] = nombres.get(fila["producto"], "")

    totales = {t: sum(d.get(t, 0) for d in por_dia) for t in TIPOS}
    totales["consultas"] = sum(totales[t] for t in TIPOS_CONSULTA)
    totales["visitantes"] = len(todas_sesiones)

    return {
        "habilitado": registro_habilitado(),
        "dias": dias,
        "totales": totales,
        "por_dia": por_dia,
        "top_productos": top_productos,
        "top_busquedas": top_busquedas,
        "consultas_por_producto": consultas_por_producto,
    }
