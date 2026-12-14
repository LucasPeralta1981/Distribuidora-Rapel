from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from database.mongodb import db
from services.jwt_service import decode_token


bearer_scheme = HTTPBearer(auto_error=False)


def _resolver_usuario(credentials: HTTPAuthorizationCredentials | None):
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o vencido",
        headers={"WWW-Authenticate": "Bearer"}
    )

    if not credentials:
        raise credentials_error

    try:
        token = credentials.credentials
        payload = decode_token(token)
        email = payload.get("sub") or payload.get("email")
    except JWTError:
        raise credentials_error

    if not email:
        raise credentials_error

    usuario = db.clientes.find_one({"email": email})

    if not usuario or not usuario.get("activo", True):
        raise credentials_error

    return {
        "email": usuario.get("email", ""),
        "rol": usuario.get("rol", "CLIENTE"),
        "activo": usuario.get("activo", True),
        "tipo": usuario.get("tipo", "B2C")
    }


def obtener_usuario_actual(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
):
    return _resolver_usuario(credentials)


def obtener_usuario_opcional(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
):
    if credentials is None:
        return None
    return _resolver_usuario(credentials)

def verificar_admin(
    usuario: dict = Depends(obtener_usuario_actual)
):

    if usuario.get("rol") != "ADMIN":

        raise HTTPException(
            status_code=403,
            detail="Acceso denegado"
        )

    return usuario


def verificar_propietario_o_admin(
    email: str,
    usuario: dict
):

    if (
        usuario.get("rol") != "ADMIN"
        and usuario.get("email", "").lower() != email.lower()
    ):
        raise HTTPException(
            status_code=403,
            detail="No tenés permiso para acceder a estos datos"
        )
    
