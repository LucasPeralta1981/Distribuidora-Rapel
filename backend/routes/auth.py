import logging
import hmac
import os
import re

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.errors import DuplicateKeyError
from database.mongodb import db
from models.cliente import Cliente
from models.usuarios_admin import CambiarPassword, CrearAdministradorInicial

from services.password_service import (
    hash_password,
    verify_password
)

from services.jwt_service import create_token
from services.security_service import obtener_usuario_actual
from services.seguridad_service import LOGIN_FALLIDOS_EMAIL, LOGIN_POR_IP

# Mismo mínimo que restablecer y cambiar contraseña (models/usuarios_admin.py).
PASSWORD_MINIMO = 12

router = APIRouter(
    prefix="/auth",
    tags=["Autenticación"]
)


@router.get("/estado-inicial")
def estado_inicial_admin():
    """Indica si todavía no existe una cuenta administrativa."""
    return {
        "requiere_configuracion": db.clientes.find_one({"rol": "ADMIN"}) is None
    }


@router.post("/inicializar-admin", status_code=201)
def inicializar_admin(datos: CrearAdministradorInicial):
    token_configurado = os.getenv("ADMIN_BOOTSTRAP_TOKEN", "")
    if len(token_configurado) < 32:
        raise HTTPException(
            status_code=503,
            detail="La configuración inicial del administrador no está habilitada.",
        )
    if not hmac.compare_digest(datos.token, token_configurado):
        raise HTTPException(status_code=403, detail="Token de configuración inválido.")
    if db.clientes.find_one({"rol": "ADMIN"}):
        raise HTTPException(status_code=409, detail="Ya existe un administrador.")

    try:
        db.configuracion.find_one_and_update(
            {"_id": "bootstrap_admin", "usado": {"$ne": True}},
            {"$set": {"usado": True, "email": datos.email}},
            upsert=True,
        )
    except DuplicateKeyError as error:
        raise HTTPException(
            status_code=409,
            detail="La configuración inicial ya fue utilizada.",
        ) from error

    if db.clientes.find_one({"email": datos.email}):
        db.configuracion.update_one(
            {"_id": "bootstrap_admin"},
            {"$set": {"usado": False}, "$unset": {"email": ""}},
        )
        raise HTTPException(status_code=409, detail="El email ya está registrado.")

    administrador = datos.model_dump(exclude={"token", "password"})
    administrador.update({
        "password": hash_password(datos.password),
        "tipo": "B2B",
        "rol": "ADMIN",
        "empresa": "RAPEL",
        "cuit": "",
        "direccion": "",
        "localidad": "",
        "provincia": "",
        "lista_precio": "MINORISTA",
        "limite_credito": 0,
        "saldo_cta_cte": 0,
        "activo": True,
        "debe_cambiar_password": False,
    })
    try:
        db.clientes.insert_one(administrador)
    except Exception:
        db.configuracion.update_one(
            {"_id": "bootstrap_admin"},
            {"$set": {"usado": False}, "$unset": {"email": ""}},
        )
        raise

    return {"ok": True, "mensaje": "Administrador creado. Ya podés iniciar sesión."}


@router.post("/cambiar-password")
def cambiar_password(
    datos: CambiarPassword,
    usuario: dict = Depends(obtener_usuario_actual),
):
    cuenta = db.clientes.find_one({"email": usuario["email"]})
    if not cuenta or not verify_password(
        datos.password_actual, cuenta.get("password", "")
    ):
        raise HTTPException(status_code=400, detail="La contraseña actual no es correcta.")

    db.clientes.update_one(
        {"_id": cuenta["_id"]},
        {
            "$set": {
                "password": hash_password(datos.password_nueva),
                "debe_cambiar_password": False,
            }
        },
    )
    return {"ok": True}

# ==========================
# REGISTRO
# ==========================
@router.post("/registro")
def registro(cliente: Cliente):

    try:
        email = cliente.email.strip().lower()
        # QA 29/12: el registro aceptaba cualquier texto como email y
        # contraseñas de 1 carácter (restablecer y cambiar exigen 12).
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise HTTPException(status_code=400, detail="Ingresá un email válido.")
        if len(cliente.password or "") < PASSWORD_MINIMO:
            raise HTTPException(
                status_code=400,
                detail=f"La contraseña debe tener al menos {PASSWORD_MINIMO} caracteres.",
            )
        if len((cliente.nombre or "").strip()) < 2:
            raise HTTPException(status_code=400, detail="Ingresá tu nombre.")
        usuario_existente = db.clientes.find_one(
            {"email": email}
        )

        if usuario_existente:

            raise HTTPException(
                status_code=400,
                detail="El email ya existe"
            )

        nuevo_cliente = cliente.model_dump()
        nuevo_cliente["email"] = email
        solicita_mayorista = bool(nuevo_cliente.pop("solicita_mayorista", False))
        empresa_solicitada = str(nuevo_cliente.pop("empresa_solicitada", "") or "").strip()[:160]
        cuit_solicitado = str(nuevo_cliente.pop("cuit_solicitado", "") or "").strip()[:20]

        # Los campos de permisos y crédito son exclusivamente del servidor.
        nuevo_cliente.update({
            "tipo": "B2C",
            "rol": "CLIENTE",
            "empresa": "",
            "cuit": "",
            "direccion": "",
            "localidad": "",
            "provincia": "",
            "lista_precio": "MINORISTA",
            "limite_credito": 0,
            "saldo_cta_cte": 0,
            "activo": True,
            "debe_cambiar_password": False,
            # Etapa 4: la verificación solo se pide antes del primer pago
            # online alto, y solo si está configurada.
            "email_verificado": False,
            "fecha_registro": datetime.now(timezone.utc).replace(tzinfo=None),
        })
        if solicita_mayorista:
            # Sigue siendo Particular hasta que el admin la apruebe en Clientes.
            nuevo_cliente["solicitud_mayorista"] = {
                "estado": "PENDIENTE",
                "empresa": empresa_solicitada,
                "cuit": cuit_solicitado,
                "fecha": datetime.now(timezone.utc),
            }

        nuevo_cliente["password"] = hash_password(
            cliente.password
        )

        resultado = db.clientes.insert_one(
            nuevo_cliente
        )

        return {
            "ok": True,
            "id": str(resultado.inserted_id)
        }

    except HTTPException:
        raise
    except Exception as e:
        logging.exception("Error al registrar cliente")
        raise HTTPException(
            status_code=500,
            detail="No se pudo completar el registro"
        ) from e

# ==========================
# LOGIN
# ==========================

def limite_login_por_ip(request: Request):
    ip = request.client.host if request.client else "desconocida"
    if LOGIN_POR_IP.sumar(ip):
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos de ingreso. Esperá unos minutos y volvé a probar."
        )


@router.post("/login", dependencies=[Depends(limite_login_por_ip)])
def login(data: dict):

    email = data.get("email")
    password = data.get("password")

    if not isinstance(email, str) or not isinstance(password, str):
        raise HTTPException(
            status_code=401,
            detail="Credenciales inválidas"
        )

    email = email.strip().lower()

    # Etapa 4: después de varios intentos fallidos se frena unos minutos.
    if LOGIN_FALLIDOS_EMAIL.superado(email):
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos fallidos. Esperá 15 minutos o recuperá tu contraseña."
        )

    usuario = db.clientes.find_one(
        {"email": email}
    )

    if (
        not usuario
        or not usuario.get("activo", True)
        or not verify_password(password, usuario.get("password", ""))
    ):

        LOGIN_FALLIDOS_EMAIL.sumar(email)
        raise HTTPException(
            status_code=401,
            detail="Credenciales inválidas"
        )

    LOGIN_FALLIDOS_EMAIL.limpiar(email)
    return respuesta_sesion(usuario)


def respuesta_sesion(usuario):
    """Respuesta de inicio de sesión común (contraseña o Google)."""
    return {

        "token": create_token(usuario["email"]),

        "usuario": {

            "nombre":
            usuario.get("nombre", ""),

            "email":
            usuario["email"],

            "rol":
            usuario.get("rol", "CLIENTE"),

            "tipo":
            usuario.get("tipo", "B2C"),

            "debe_cambiar_password": bool(
                usuario.get("debe_cambiar_password", False)
            )
        }
    }
