"""Auditoría de los endpoints de administración que ya existían.

En vez de tocar cada ruta vieja, este middleware mira las modificaciones
(POST/PUT/PATCH/DELETE) a productos, precios, pedidos, proveedores y cupones:
lee el documento antes, deja correr la ruta y, si respondió bien, lo vuelve a
leer y guarda la diferencia en ``auditoria``. Las rutas nuevas (clientes,
descuentos, gastos, ofertas de proveedor, seriales) auditan por su cuenta.

Nunca cambia la respuesta ni frena la operación: cualquier error se ignora.
"""

import json
import re
from urllib.parse import unquote

from bson import ObjectId
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware

from services import auditoria_service

METODOS = {"POST", "PUT", "PATCH", "DELETE"}

# (patrón, entidad, colección, campo clave). Orden: de lo más específico a lo general.
RUTAS = [
    (re.compile(r"^/productos/precios-masivo/?$"), "precio", None, None),
    (re.compile(r"^/productos/precios-migrar/?$"), "precio", None, None),
    (re.compile(r"^/productos/stock/([^/]+)/?$"), "producto", "productos", "codigo"),
    (re.compile(r"^/productos/precio-mayorista/([^/]+)/?$"), "precio", "productos", "codigo"),
    (re.compile(r"^/productos/([^/]+)/precio/?$"), "precio", "productos", "codigo"),
    (re.compile(r"^/productos/?([^/]*)/?$"), "producto", "productos", "codigo"),
    (re.compile(r"^/admin/pedido/([^/]+)/[a-z-]+/?$"), "pedido", "pedidos", "_id"),
    (re.compile(r"^/pedidos/([^/]+)/(?:estado|preparar|despachar|entregar|cancelar)/?$"), "pedido", "pedidos", "_id"),
    (re.compile(r"^/proveedores/?([^/]*)/?$"), "proveedor", "proveedores", "_id"),
    (re.compile(r"^/cupones/?((?!validar)[^/]*)/?$"), "descuento", "cupones", "codigo"),
]


# Rutas que ya guardan su propia línea de auditoría (con motivo): el middleware no las toca.
RUTAS_CON_AUDITORIA_PROPIA = [
    re.compile(r"^/productos/estado-masivo/?$"),
]


def ruta_auditada(metodo: str, ruta: str):
    if metodo not in METODOS:
        return None
    if any(patron.match(ruta) for patron in RUTAS_CON_AUDITORIA_PROPIA):
        return None
    for patron, entidad, coleccion, campo in RUTAS:
        coincidencia = patron.match(ruta)
        if coincidencia:
            clave = unquote(coincidencia.group(1)) if coincidencia.groups() else ""
            return entidad, coleccion, campo, clave
    return None


def _filtro(campo, clave):
    if campo == "_id":
        try:
            return {"_id": ObjectId(clave)}
        except Exception:
            return None
    return {campo: clave}


def _email_del_token(autorizacion: str) -> str:
    try:
        from services.jwt_service import decode_token
        token = autorizacion.split(" ", 1)[1].strip()
        payload = decode_token(token)
        return str(payload.get("sub") or payload.get("email") or "desconocido")
    except Exception:
        return "desconocido"


def _base():
    from database.mongodb import db
    return db


class AuditoriaMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        destino = None
        try:
            autorizacion = request.headers.get("authorization", "")
            if autorizacion.lower().startswith("bearer "):
                destino = ruta_auditada(request.method.upper(), request.url.path)
        except Exception:
            destino = None
        if destino is None:
            return await call_next(request)

        entidad, coleccion, campo, clave = destino
        antes = None
        cuerpo = None
        try:
            crudo = await request.body()
            if crudo and len(crudo) < 200_000:
                cuerpo = json.loads(crudo)
        except Exception:
            cuerpo = None

        # Las vistas previas (dry_run) no cambian nada: no se auditan.
        vista_previa = (
            (isinstance(cuerpo, dict) and cuerpo.get("dry_run") is True)
            or (request.url.path.rstrip("/").endswith("precios-masivo")
                and not (isinstance(cuerpo, dict) and cuerpo.get("dry_run") is False))
            or (request.url.path.rstrip("/").endswith("precios-migrar")
                and request.query_params.get("dry_run", "true").lower() != "false")
        )
        if vista_previa:
            return await call_next(request)

        filtro = _filtro(campo, clave) if coleccion and clave else None
        if filtro is not None:
            try:
                antes = await run_in_threadpool(auditoria_service.leer, getattr(_base(), coleccion), filtro)
            except Exception:
                antes = None

        respuesta = await call_next(request)

        try:
            if respuesta.status_code < 400:
                despues = None
                if filtro is not None:
                    despues = await run_in_threadpool(auditoria_service.leer, getattr(_base(), coleccion), filtro)
                elif isinstance(cuerpo, dict):
                    despues = cuerpo
                await run_in_threadpool(
                    auditoria_service.registrar,
                    _base(),
                    _email_del_token(autorizacion),
                    entidad,
                    f"{request.method.upper()} {request.url.path}",
                    clave or (cuerpo.get("codigo") if isinstance(cuerpo, dict) else ""),
                    antes,
                    despues,
                    {"filtro_masivo": cuerpo} if coleccion is None and isinstance(cuerpo, dict) else None,
                )
        except Exception:
            pass
        return respuesta
