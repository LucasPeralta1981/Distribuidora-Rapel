"""Ingreso con Google y recuperación de contraseña.

Todo queda deshabilitado si falta su configuración:
- Google: requiere GOOGLE_CLIENT_ID (si falta, /auth/google responde 503).
- Email de recuperación: requiere SMTP_HOST y SMTP_FROM (si faltan, se
  registra un aviso y la respuesta al usuario es la misma de siempre).
"""

import hashlib
import logging
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import DuplicateKeyError

from database.mongodb import db
from routes.auth import respuesta_sesion
from services.email_service import enviar_email
from services.password_service import hash_password

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Autenticación"])

MENSAJE_GENERICO = (
    "Si el email corresponde a una cuenta registrada con contraseña, "
    "te enviamos un enlace para restablecerla. Revisá tu correo (y la carpeta de spam)."
)
VIGENCIA_TOKEN = timedelta(hours=1)
MAX_SOLICITUDES_POR_EMAIL_HORA = 3
MAX_SOLICITUDES_POR_IP = 10
VENTANA_IP_SEGUNDOS = 15 * 60

_solicitudes_por_ip: dict[str, list[float]] = {}
_candado_ip = threading.Lock()


def _ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _limite_ip_superado(ip: str) -> bool:
    """Límite simple en memoria por IP (por instancia de Cloud Run)."""
    ahora = time.monotonic()
    with _candado_ip:
        recientes = [t for t in _solicitudes_por_ip.get(ip, []) if ahora - t < VENTANA_IP_SEGUNDOS]
        superado = len(recientes) >= MAX_SOLICITUDES_POR_IP
        if not superado:
            recientes.append(ahora)
        _solicitudes_por_ip[ip] = recientes
        if len(_solicitudes_por_ip) > 5000:
            _solicitudes_por_ip.clear()
        return superado


def _ip_cliente(request: Request) -> str:
    # uvicorn corre con --proxy-headers: request.client ya es la IP real.
    return request.client.host if request.client else "desconocida"


# ==========================================
# LOGIN CON GOOGLE
# ==========================================

class IngresoGoogle(BaseModel):
    model_config = ConfigDict(extra="ignore")
    credential: str = Field(min_length=20, max_length=5000)


def verificar_token_google(credential: str, client_id: str) -> dict:
    """Valida el ID token de Google Identity Services (firma, audiencia, vencimiento)."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(credential, google_requests.Request(), client_id)


@router.get("/google/estado")
def estado_google():
    return {"habilitado": bool(os.getenv("GOOGLE_CLIENT_ID", "").strip())}


@router.post("/google")
def ingresar_con_google(datos: IngresoGoogle):
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(status_code=503, detail="El ingreso con Google no está habilitado.")

    try:
        info = verificar_token_google(datos.credential, client_id)
    except Exception:
        raise HTTPException(status_code=401, detail="No se pudo validar la cuenta de Google.")

    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(status_code=401, detail="No se pudo validar la cuenta de Google.")
    email = str(info.get("email") or "").strip().lower()
    verificado = info.get("email_verified") in (True, "true", "True")
    sub = str(info.get("sub") or "")
    if not email or not verificado or not sub:
        raise HTTPException(status_code=401, detail="Tu cuenta de Google no tiene un email verificado.")

    usuario = db.clientes.find_one({"email": email})
    if usuario:
        if not usuario.get("activo", True):
            raise HTTPException(status_code=401, detail="Credenciales inválidas")
        if usuario.get("rol") == "ADMIN":
            raise HTTPException(
                status_code=403,
                detail="Las cuentas administrativas ingresan con email y contraseña.",
            )
        if usuario.get("google_sub") and usuario["google_sub"] != sub:
            raise HTTPException(status_code=401, detail="No se pudo validar la cuenta de Google.")
        if not usuario.get("google_sub"):
            db.clientes.update_one({"_id": usuario["_id"]}, {"$set": {"google_sub": sub}})
        return respuesta_sesion(usuario)

    nombre = str(info.get("name") or email.split("@")[0]).strip()[:120]
    nuevo = {
        "tipo": "B2C",
        "rol": "CLIENTE",
        "empresa": "",
        "nombre": nombre,
        "email": email,
        "telefono": "",
        "password": "",
        "cuit": "",
        "direccion": "",
        "localidad": "",
        "provincia": "",
        "lista_precio": "MINORISTA",
        "limite_credito": 0,
        "saldo_cta_cte": 0,
        "activo": True,
        "debe_cambiar_password": False,
        "google_sub": sub,
        "origen_registro": "GOOGLE",
        # Google ya verificó el email (Etapa 4).
        "email_verificado": True,
        "fecha_registro": _ahora(),
    }
    try:
        db.clientes.insert_one(nuevo)
    except DuplicateKeyError:
        # Alta simultánea: se usa la cuenta que ya quedó creada.
        nuevo = db.clientes.find_one({"email": email}) or nuevo
    return respuesta_sesion(nuevo)


# ==========================================
# OLVIDÉ MI CONTRASEÑA
# ==========================================

class SolicitudRecuperacion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    email: str = Field(min_length=3, max_length=254)


class RestablecerPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=200)
    password_nueva: str = Field(min_length=12, max_length=128)


def _enviar_email_recuperacion(destino: str, nombre: str, enlace: str):
    saludo = f"Hola {nombre}," if nombre else "Hola,"
    texto = (
        f"{saludo}\n\n"
        "Recibimos un pedido para restablecer la contraseña de tu cuenta en Distribuidora R.A.P.E.L.\n"
        f"Abrí este enlace para elegir una nueva (vence en 1 hora y sirve una sola vez):\n\n{enlace}\n\n"
        "Si no lo pediste, ignorá este mensaje: tu contraseña no cambia.\n"
    )
    enviar_email(destino, "Restablecer tu contraseña - R.A.P.E.L", texto)


@router.post("/olvide-password")
def olvide_password(datos: SolicitudRecuperacion, request: Request, tareas: BackgroundTasks):
    respuesta = {"ok": True, "mensaje": MENSAJE_GENERICO}

    if _limite_ip_superado(_ip_cliente(request)):
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos. Esperá unos minutos y volvé a probar.",
        )

    email = datos.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return respuesta

    try:
        usuario = db.clientes.find_one({"email": email})
        # Solo cuentas activas con contraseña propia (las de Google no tienen).
        if not usuario or not usuario.get("activo", True) or not usuario.get("password"):
            return respuesta

        ahora = _ahora()
        recientes = db.password_resets.count_documents(
            {"email": email, "creado": {"$gte": ahora - timedelta(hours=1)}}
        )
        if recientes >= MAX_SOLICITUDES_POR_EMAIL_HORA:
            return respuesta

        token = secrets.token_urlsafe(32)
        db.password_resets.update_many(
            {"email": email, "usado": False},
            {"$set": {"usado": True, "invalidado": ahora}},
        )
        db.password_resets.insert_one({
            "email": email,
            "token_hash": hash_token(token),
            "creado": ahora,
            "expira": ahora + VIGENCIA_TOKEN,
            "usado": False,
        })
    except Exception:
        logger.exception("No se pudo registrar la solicitud de recuperación.")
        return respuesta

    base = os.getenv("FRONTEND_PUBLIC_URL", "http://localhost:3000").rstrip("/")
    enlace = f"{base}/restablecer-password?token={token}"
    tareas.add_task(_enviar_email_recuperacion, email, usuario.get("nombre", ""), enlace)
    return respuesta


@router.post("/restablecer-password")
def restablecer_password(datos: RestablecerPassword):
    error = HTTPException(
        status_code=400,
        detail="El enlace no es válido o ya venció. Pedí uno nuevo.",
    )
    ahora = _ahora()
    registro = db.password_resets.find_one_and_update(
        {"token_hash": hash_token(datos.token), "usado": False, "expira": {"$gt": ahora}},
        {"$set": {"usado": True, "usado_en": ahora}},
    )
    if not registro:
        raise error

    usuario = db.clientes.find_one({"email": registro.get("email")})
    if not usuario or not usuario.get("activo", True):
        raise error

    db.clientes.update_one(
        {"_id": usuario["_id"]},
        {"$set": {"password": hash_password(datos.password_nueva), "debe_cambiar_password": False}},
    )
    return {"ok": True, "mensaje": "Contraseña actualizada. Ya podés iniciar sesión."}
