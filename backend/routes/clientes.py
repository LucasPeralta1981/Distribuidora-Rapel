from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError
from database.mongodb import db
from models.usuarios_admin import UsuarioAdministrado
from services.password_service import hash_password
from services.security_service import (
    obtener_usuario_actual,
    verificar_admin,
    verificar_propietario_o_admin
)

router = APIRouter(
    prefix="/clientes",
    tags=["Clientes"]
)


@router.get("/", dependencies=[Depends(verificar_admin)])
def listar_clientes():

    clientes = []

    for cliente in db.clientes.find():

        cliente["_id"] = str(
            cliente["_id"]
        )

        cliente.pop(
            "password",
            None
        )

        clientes.append(cliente)

    return clientes


@router.post("/", status_code=201, dependencies=[Depends(verificar_admin)])
def crear_cliente(datos: UsuarioAdministrado):
    if db.clientes.find_one({"email": datos.email}):
        raise HTTPException(status_code=409, detail="El email ya está registrado.")

    cliente = datos.model_dump(exclude={"password"})
    cliente.update({
        "password": hash_password(datos.password),
        "tipo": datos.tipo,
        "rol": "CLIENTE",
        "empresa": datos.empresa if datos.tipo == "B2B" else "",
        "cuit": datos.cuit if datos.tipo == "B2B" else "",
        "direccion": datos.direccion if datos.tipo == "B2B" else "",
        "localidad": datos.localidad if datos.tipo == "B2B" else "",
        "provincia": datos.provincia if datos.tipo == "B2B" else "",
        "lista_precio": "MAYORISTA" if datos.tipo == "B2B" else "MINORISTA",
        "limite_credito": 0,
        "saldo_cta_cte": 0,
        "activo": True,
        "debe_cambiar_password": True,
        "creado_en": datetime.now(timezone.utc),
    })
    try:
        resultado = db.clientes.insert_one(cliente)
    except DuplicateKeyError as error:
        raise HTTPException(status_code=409, detail="El email ya está registrado.") from error
    return {
        "ok": True,
        "id": str(resultado.inserted_id),
        "tipo": datos.tipo,
        "debe_cambiar_password": True,
    }


@router.get("/{email}")
def obtener_cliente(
    email: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    cliente = db.clientes.find_one(
        {"email": email}
    )

    if cliente:

        cliente["_id"] = str(
            cliente["_id"]
        )

        cliente.pop(
            "password",
            None
        )

    return cliente
