from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from database.mongodb import db
from models.usuarios_admin import UsuarioAdministrado
from services import auditoria_service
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

# Etapa 3: estados de cliente. INACTIVO y BLOQUEADO no pueden ingresar ni comprar
# (se guarda activo=False, que ya usan el login, Google y cada pedido autenticado).
ESTADOS_CLIENTE = ("ACTIVO", "MAYORISTA", "VIP", "MOROSO", "INACTIVO", "BLOQUEADO")
ESTADOS_SIN_ACCESO = {"INACTIVO", "BLOQUEADO"}


class CambioEstadoCliente(BaseModel):
    estado: str = Field(min_length=1, max_length=20)
    nota: str = Field(default="", max_length=500)


class CambioTipoCliente(BaseModel):
    # B2B = Taller / Comercio (precios mayoristas); B2C = Particular.
    tipo: str = Field(min_length=3, max_length=3)
    empresa: str = Field(default="", max_length=160)
    cuit: str = Field(default="", max_length=20)
    nota: str = Field(default="", max_length=500)


class RechazoSolicitud(BaseModel):
    nota: str = Field(default="", max_length=500)


def _solicitud_visible(cliente: dict):
    solicitud = cliente.get("solicitud_mayorista")
    if not isinstance(solicitud, dict):
        return None
    fecha = solicitud.get("fecha")
    return {
        "estado": str(solicitud.get("estado") or "").upper(),
        "empresa": solicitud.get("empresa", ""),
        "cuit": solicitud.get("cuit", ""),
        "fecha": fecha.isoformat() if isinstance(fecha, datetime) else fecha,
        "nota": solicitud.get("nota", ""),
    }


def estado_de_cliente(cliente: dict) -> str:
    estado = str(cliente.get("estado_cliente") or "").upper()
    if estado in ESTADOS_CLIENTE:
        return estado
    return "ACTIVO" if cliente.get("activo", True) else "INACTIVO"


def _cliente_gestionable(email: str, usuario: dict) -> dict:
    cliente = db.clientes.find_one({"email": email})
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    if cliente.get("rol") == "ADMIN":
        raise HTTPException(status_code=403, detail="Las cuentas administrativas no se gestionan desde acá.")
    if isinstance(usuario, dict) and usuario.get("email", "").lower() == email.lower():
        raise HTTPException(status_code=400, detail="No podés cambiar el estado de tu propia cuenta.")
    return cliente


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


# ==========================================
# ETAPA 3: GESTIÓN DE CLIENTES (estados, desactivar, borrar)
# ==========================================

@router.get("/gestion/lista", dependencies=[Depends(verificar_admin)])
def listar_clientes_gestion():
    pedidos_por_cliente = {}
    for fila in db.pedidos.aggregate([
        {"$group": {"_id": "$cliente_email", "pedidos": {"$sum": 1}, "ultimo": {"$max": "$fecha"}}}
    ]):
        pedidos_por_cliente[fila["_id"]] = fila
    resultado = []
    for cliente in db.clientes.find({}, {"password": 0}):
        datos = pedidos_por_cliente.get(cliente.get("email"), {})
        ultimo = datos.get("ultimo")
        resultado.append({
            "_id": str(cliente["_id"]),
            "email": cliente.get("email", ""),
            "nombre": cliente.get("nombre", ""),
            "empresa": cliente.get("empresa", ""),
            "telefono": cliente.get("telefono", ""),
            "provincia": cliente.get("provincia", ""),
            "cuit": cliente.get("cuit", ""),
            "solicitud_mayorista": _solicitud_visible(cliente),
            "tipo": cliente.get("tipo", "B2C"),
            "rol": cliente.get("rol", "CLIENTE"),
            "activo": cliente.get("activo", True),
            "estado_cliente": estado_de_cliente(cliente),
            "nota_estado": cliente.get("nota_estado", ""),
            "pedidos": datos.get("pedidos", 0),
            "ultimo_pedido": ultimo.isoformat() if isinstance(ultimo, datetime) else ultimo,
        })
    return {"estados": list(ESTADOS_CLIENTE), "clientes": resultado}


@router.patch("/{email}/estado")
def cambiar_estado_cliente(email: str, datos: CambioEstadoCliente, usuario: dict = Depends(verificar_admin)):
    estado = datos.estado.strip().upper()
    if estado not in ESTADOS_CLIENTE:
        raise HTTPException(status_code=400, detail=f"Estado inválido ({', '.join(ESTADOS_CLIENTE)}).")
    cliente = _cliente_gestionable(email, usuario)
    cambios = {
        "estado_cliente": estado,
        "activo": estado not in ESTADOS_SIN_ACCESO,
        "nota_estado": datos.nota.strip(),
        "estado_actualizado_en": datetime.now(timezone.utc),
    }
    # Aprobar como mayorista habilita los precios mayoristas: el precio se
    # calcula por ``tipo == "B2B"`` (precio_service), no por el estado.
    # Antes el estado decía "Mayorista" pero seguía comprando a precio minorista.
    # Otros estados no cambian el tipo (un mayorista moroso sigue siendo B2B).
    if estado == "MAYORISTA":
        cambios["tipo"] = "B2B"
        cambios["lista_precio"] = "MAYORISTA"
    db.clientes.update_one({"_id": cliente["_id"]}, {"$set": cambios})
    auditoria_service.registrar(
        db, usuario, "cliente", "estado", email,
        {"estado_cliente": estado_de_cliente(cliente), "activo": cliente.get("activo", True),
         "nota_estado": cliente.get("nota_estado", ""), "tipo": cliente.get("tipo", "B2C"),
         "lista_precio": cliente.get("lista_precio", "MINORISTA")},
        {k: v for k, v in cambios.items() if k != "estado_actualizado_en"},
    )
    return {"ok": True, "estado_cliente": estado, "activo": cambios["activo"]}


# ==========================================
# admin-hoy: TALLER / COMERCIO (B2B) <-> PARTICULAR (B2C)
# ==========================================

@router.post("/{email}/tipo")
def cambiar_tipo_cliente(email: str, datos: CambioTipoCliente, usuario: dict = Depends(verificar_admin)):
    """Convierte una cuenta común en Taller/Comercio (precios mayoristas) o al revés.

    También es el "Aprobar" de la lista de Mayoristas por aprobar.
    """
    tipo = datos.tipo.strip().upper()
    if tipo not in ("B2B", "B2C"):
        raise HTTPException(status_code=400, detail="Tipo inválido: Taller/Comercio (B2B) o Particular (B2C).")
    cliente = _cliente_gestionable(email, usuario)
    estado_actual = estado_de_cliente(cliente)
    ahora = datetime.now(timezone.utc)
    cambios = {"tipo": tipo, "lista_precio": "MAYORISTA" if tipo == "B2B" else "MINORISTA"}
    if tipo == "B2B":
        solicitud = cliente.get("solicitud_mayorista") if isinstance(cliente.get("solicitud_mayorista"), dict) else {}
        empresa = datos.empresa.strip() or str(cliente.get("empresa") or "").strip() or str(solicitud.get("empresa") or "").strip()
        cuit = datos.cuit.strip() or str(cliente.get("cuit") or "").strip() or str(solicitud.get("cuit") or "").strip()
        if empresa:
            cambios["empresa"] = empresa
        if cuit:
            cambios["cuit"] = cuit
        # Un cliente común (ACTIVO) pasa a figurar como Mayorista; si estaba
        # VIP, moroso o bloqueado, se respeta ese estado.
        if estado_actual == "ACTIVO":
            cambios["estado_cliente"] = "MAYORISTA"
        if solicitud:
            cambios["solicitud_mayorista.estado"] = "APROBADA"
            cambios["solicitud_mayorista.resuelta_en"] = ahora
    else:
        if estado_actual == "MAYORISTA":
            cambios["estado_cliente"] = "ACTIVO"
    if datos.nota.strip():
        cambios["nota_estado"] = datos.nota.strip()
    db.clientes.update_one({"_id": cliente["_id"]}, {"$set": cambios})
    auditoria_service.registrar(
        db, usuario, "cliente", "tipo", email,
        {"tipo": cliente.get("tipo", "B2C"), "lista_precio": cliente.get("lista_precio", "MINORISTA"),
         "estado_cliente": estado_actual},
        {k: v for k, v in cambios.items() if not k.startswith("solicitud_mayorista.")},
        motivo=datos.nota.strip() or None,
    )
    return {"ok": True, "tipo": tipo, "estado_cliente": cambios.get("estado_cliente", estado_actual)}


@router.post("/{email}/solicitud-mayorista/rechazar")
def rechazar_solicitud_mayorista(email: str, datos: RechazoSolicitud, usuario: dict = Depends(verificar_admin)):
    cliente = _cliente_gestionable(email, usuario)
    solicitud = cliente.get("solicitud_mayorista")
    if not isinstance(solicitud, dict) or str(solicitud.get("estado") or "").upper() != "PENDIENTE":
        raise HTTPException(status_code=409, detail="Este cliente no tiene una solicitud pendiente.")
    db.clientes.update_one({"_id": cliente["_id"]}, {"$set": {
        "solicitud_mayorista.estado": "RECHAZADA",
        "solicitud_mayorista.nota": datos.nota.strip(),
        "solicitud_mayorista.resuelta_en": datetime.now(timezone.utc),
    }})
    auditoria_service.registrar(
        db, usuario, "cliente", "rechazar_mayorista", email,
        {"solicitud": "PENDIENTE"}, {"solicitud": "RECHAZADA"}, motivo=datos.nota.strip() or None,
    )
    return {"ok": True}


@router.post("/{email}/desactivar")
def desactivar_cliente(email: str, usuario: dict = Depends(verificar_admin)):
    return cambiar_estado_cliente(email, CambioEstadoCliente(estado="INACTIVO"), usuario)


@router.post("/{email}/reactivar")
def reactivar_cliente(email: str, usuario: dict = Depends(verificar_admin)):
    return cambiar_estado_cliente(email, CambioEstadoCliente(estado="ACTIVO"), usuario)


@router.delete("/{email}")
def eliminar_cliente(email: str, confirmar: str = Query(default=""), usuario: dict = Depends(verificar_admin)):
    """Borrado definitivo SOLO para clientes sin pedidos y con confirmación (?confirmar=<email>)."""
    cliente = _cliente_gestionable(email, usuario)
    if confirmar.strip().lower() != email.strip().lower():
        raise HTTPException(status_code=400, detail="Para borrar, confirmá escribiendo el email del cliente.")
    if db.pedidos.count_documents({"cliente_email": cliente.get("email")}) > 0:
        raise HTTPException(
            status_code=409,
            detail="El cliente tiene pedidos: no se puede borrar. Desactivalo para conservar su historial.",
        )
    db.clientes.delete_one({"_id": cliente["_id"]})
    db.carritos.delete_many({"cliente_email": cliente.get("email")})
    auditoria_service.registrar(db, usuario, "cliente", "eliminar", email,
                                {k: v for k, v in cliente.items() if k != "password"}, None)
    return {"ok": True, "eliminado": email}
