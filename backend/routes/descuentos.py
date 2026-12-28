"""Etapa 3: descuentos especiales por cliente, marca o rubro."""

from datetime import date, datetime, time, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services import auditoria_service
from services.descuento_service import TIPOS, descripcion, descuentos_vigentes
from services.security_service import obtener_usuario_actual, verificar_admin

router = APIRouter(prefix="/descuentos", tags=["Descuentos especiales"])


class DescuentoBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tipo: str = Field(min_length=1, max_length=20)
    valor: str = Field(min_length=1, max_length=160)  # email, marca o rubro
    porcentaje: float = Field(gt=0, le=90)
    acumulable: bool = False
    cliente_email: str = Field(default="", max_length=254)  # opcional: marca/rubro solo para este cliente
    nombre: str = Field(default="", max_length=120)
    desde: date | None = None
    hasta: date | None = None
    activo: bool = True
    nota: str = Field(default="", max_length=500)


class EditarDescuento(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    porcentaje: float | None = Field(default=None, gt=0, le=90)
    acumulable: bool | None = None
    cliente_email: str | None = Field(default=None, max_length=254)
    nombre: str | None = Field(default=None, max_length=120)
    desde: date | None = None
    hasta: date | None = None
    activo: bool | None = None
    nota: str | None = Field(default=None, max_length=500)


def _dt(valor):
    return datetime.combine(valor, time(), tzinfo=timezone.utc) if isinstance(valor, date) and not isinstance(valor, datetime) else valor


def _serializar(documento: dict) -> dict:
    resultado = dict(documento)
    resultado["_id"] = str(resultado["_id"])
    for clave in ("desde", "hasta", "creado_en", "actualizado_en"):
        if isinstance(resultado.get(clave), datetime):
            resultado[clave] = resultado[clave].isoformat()
    return resultado


def _oid(valor):
    try:
        return ObjectId(valor)
    except Exception as error:
        raise HTTPException(status_code=400, detail="Descuento inválido") from error


@router.get("/", dependencies=[Depends(verificar_admin)])
def listar_descuentos():
    return [_serializar(d) for d in db.descuentos.find().sort("creado_en", -1)]


@router.post("/", status_code=201)
def crear_descuento(datos: DescuentoBase, usuario: dict = Depends(verificar_admin)):
    tipo = datos.tipo.strip().lower()
    if tipo not in TIPOS:
        raise HTTPException(status_code=400, detail="Tipo inválido (cliente, marca o categoria).")
    if datos.desde and datos.hasta and datos.hasta < datos.desde:
        raise HTTPException(status_code=400, detail="La fecha 'hasta' no puede ser anterior a 'desde'.")
    documento = datos.model_dump()
    documento.update({
        "tipo": tipo,
        "valor": datos.valor.lower() if tipo == "cliente" else datos.valor,
        "cliente_email": datos.cliente_email.lower(),
        "desde": _dt(datos.desde),
        "hasta": _dt(datos.hasta),
        "creado_en": datetime.now(timezone.utc),
    })
    if tipo == "cliente" and not db.clientes.find_one({"email": documento["valor"]}):
        raise HTTPException(status_code=404, detail="No existe un cliente con ese email.")
    resultado = db.descuentos.insert_one(documento)
    auditoria_service.registrar(db, usuario, "descuento", "crear", str(resultado.inserted_id), None, documento)
    return {"ok": True, "id": str(resultado.inserted_id)}


@router.put("/{descuento_id}")
def editar_descuento(descuento_id: str, datos: EditarDescuento, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(descuento_id)
    antes = db.descuentos.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Descuento no encontrado")
    cambios = datos.model_dump(exclude_unset=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar")
    for clave in ("desde", "hasta"):
        if clave in cambios:
            cambios[clave] = _dt(cambios[clave])
    if "cliente_email" in cambios and cambios["cliente_email"] is not None:
        cambios["cliente_email"] = cambios["cliente_email"].lower()
    cambios["actualizado_en"] = datetime.now(timezone.utc)
    db.descuentos.update_one({"_id": identificador}, {"$set": cambios})
    auditoria_service.registrar(db, usuario, "descuento", "editar", descuento_id, antes, {**antes, **cambios})
    return {"ok": True}


@router.delete("/{descuento_id}")
def eliminar_descuento(descuento_id: str, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(descuento_id)
    antes = db.descuentos.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Descuento no encontrado")
    db.descuentos.delete_one({"_id": identificador})
    auditoria_service.registrar(db, usuario, "descuento", "eliminar", descuento_id, antes, None)
    return {"ok": True}


@router.get("/mios")
def mis_descuentos(usuario: dict = Depends(obtener_usuario_actual)):
    """Descuentos vigentes del cliente (para mostrarlos en la tienda)."""
    return [
        {"tipo": d.get("tipo"), "valor": d.get("valor") if d.get("tipo") != "cliente" else "",
         "porcentaje": d.get("porcentaje"), "descripcion": descripcion(d)}
        for d in descuentos_vigentes(db, usuario.get("email"))
    ]
