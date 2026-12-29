"""Reglas de precio mayorista (clientes B2B) por marca y rubro.

Ver el orden de prioridad y el piso de costo en ``services/mayorista_service``.
El precio por regla se calcula al vuelo; acá sólo se administran las reglas
y se muestra una vista previa de a cuántos productos afectan.
"""

from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services import auditoria_service, mayorista_service
from services.catalogo_service import filtro_marca
from services.security_service import verificar_admin

router = APIRouter(prefix="/reglas-mayorista", tags=["Precio mayorista"])

MAXIMO_EJEMPLOS = 8
PROYECCION = {
    campo: 1 for campo in (
        "codigo", "nombre", "marca", "proveedor", "categoria", "tipo", "precio", "precio_mayorista",
        "precio_costo", "maestro_codigo", "venta_habilitada", "solo_consulta",
    )
}


class ReglaBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    marca: str = Field(min_length=1, max_length=120)
    categoria: str = Field(default="", max_length=120)      # rubro
    subcategoria: str = Field(default="", max_length=120)   # campo ``tipo`` del producto
    contiene: str = Field(default="", max_length=300)       # palabras en el nombre, separadas por coma
    porcentaje: float = Field(gt=0, le=90)
    nombre: str = Field(default="", max_length=120)
    nota: str = Field(default="", max_length=500)
    activo: bool = True


class EditarRegla(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    marca: str | None = Field(default=None, min_length=1, max_length=120)
    categoria: str | None = Field(default=None, max_length=120)
    subcategoria: str | None = Field(default=None, max_length=120)
    contiene: str | None = Field(default=None, max_length=300)
    porcentaje: float | None = Field(default=None, gt=0, le=90)
    nombre: str | None = Field(default=None, max_length=120)
    nota: str | None = Field(default=None, max_length=500)
    activo: bool | None = None


class VistaPrevia(ReglaBase):
    regla_id: str = Field(default="", max_length=40)  # al editar: la regla que se reemplaza


class QuitarManuales(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aplicar: bool = False


def _oid(valor):
    try:
        return ObjectId(valor)
    except Exception as error:
        raise HTTPException(status_code=400, detail="Regla inválida") from error


def _serializar(documento: dict) -> dict:
    resultado = dict(documento)
    resultado["_id"] = str(resultado["_id"])
    for clave in ("creado_en", "actualizado_en"):
        if isinstance(resultado.get(clave), datetime):
            resultado[clave] = resultado[clave].isoformat()
    resultado["especificidad"] = mayorista_service.especificidad(documento)
    return resultado


def _clave(regla: dict) -> tuple:
    return (
        mayorista_service.normalizar(regla.get("marca")),
        mayorista_service.normalizar(regla.get("categoria")),
        mayorista_service.normalizar(regla.get("subcategoria")),
        tuple(sorted(mayorista_service.palabras(regla.get("contiene")))),
    )


def _verificar_duplicado(regla: dict, excluir=None):
    clave = _clave(regla)
    for otra in db.reglas_mayorista.find({}):
        if excluir is not None and otra.get("_id") == excluir:
            continue
        if _clave(otra) == clave:
            raise HTTPException(
                status_code=409,
                detail="Ya hay una regla para esa misma marca y rubro. Editala en lugar de crear otra.",
            )


def _productos_de_marca(marca: str):
    filtro = {"$and": [
        {"activo": True},
        filtro_marca(marca),
    ]}
    return list(db.productos.find(filtro, PROYECCION))


def _vendible(producto) -> bool:
    try:
        precio = float(producto.get("precio") or 0)
    except (TypeError, ValueError):
        precio = 0
    return (
        producto.get("venta_habilitada") is not False
        and not producto.get("solo_consulta")
        and precio > 0
    )


def _analizar(regla: dict, excluir_id=None) -> dict:
    """Qué pasaría con esta regla (activa) junto a las demás reglas activas."""
    otras = [
        r for r in mayorista_service.reglas_activas(db)
        if excluir_id is None or r.get("_id") != excluir_id
    ]
    candidata = {**regla, "activo": True, "_id": regla.get("_id") or "nueva"}
    reglas = otras + [candidata]

    coinciden = []
    for producto in _productos_de_marca(regla["marca"]):
        if _vendible(producto) and mayorista_service.coincide(candidata, producto):
            coinciden.append(producto)

    codigos = [c for p in coinciden for c in mayorista_service.codigos_costo(p)]
    costos = mayorista_service.costos_por_codigo(codigos, db)

    resumen = {
        "coinciden": len(coinciden),
        "aplica": 0,                 # productos donde ESTA regla define el precio
        "gana_otra_regla": 0,        # una regla más específica (o de menor %) manda
        "con_precio_manual": 0,      # el precio mayorista cargado a mano gana
        "topeados_por_costo": 0,
        "sin_costo": 0,
        "ejemplos": [],
    }
    for producto in coinciden:
        if producto.get("precio_mayorista") is not None:
            resumen["con_precio_manual"] += 1
            continue
        ganadora = mayorista_service.regla_para(producto, reglas)
        if ganadora is not candidata:
            resumen["gana_otra_regla"] += 1
            continue
        calculo = mayorista_service.calcular(producto, reglas=reglas, costos=costos)
        if calculo["precio"] is None:
            continue
        resumen["aplica"] += 1
        if calculo["topeado_por_costo"]:
            resumen["topeados_por_costo"] += 1
        if calculo["costo"] is None:
            resumen["sin_costo"] += 1
        if len(resumen["ejemplos"]) < MAXIMO_EJEMPLOS:
            resumen["ejemplos"].append({
                "codigo": producto.get("codigo"),
                "nombre": producto.get("nombre"),
                "precio": float(producto.get("precio") or 0),
                "precio_mayorista": float(calculo["precio"]),
                "topeado_por_costo": calculo["topeado_por_costo"],
            })
    return resumen


def _documento(datos: ReglaBase) -> dict:
    documento = datos.model_dump()
    documento["contiene"] = ", ".join(mayorista_service.palabras(datos.contiene)) if datos.contiene else ""
    return documento


@router.get("/", dependencies=[Depends(verificar_admin)])
def listar_reglas():
    reglas = [_serializar(r) for r in db.reglas_mayorista.find({})]
    reglas.sort(key=lambda r: (
        mayorista_service.normalizar(r.get("marca")), r["especificidad"],
        mayorista_service.normalizar(r.get("categoria")), mayorista_service.normalizar(r.get("contiene")),
    ))
    return reglas


@router.post("/vista-previa", dependencies=[Depends(verificar_admin)])
def vista_previa(datos: VistaPrevia):
    regla = _documento(ReglaBase(**datos.model_dump(exclude={"regla_id"})))
    excluir = _oid(datos.regla_id) if datos.regla_id else None
    if excluir is not None:
        regla["_id"] = excluir
    return _analizar(regla, excluir)


@router.post("/", status_code=201)
def crear_regla(datos: ReglaBase, usuario: dict = Depends(verificar_admin)):
    documento = _documento(datos)
    _verificar_duplicado(documento)
    documento["creado_en"] = datetime.now(timezone.utc)
    resultado = db.reglas_mayorista.insert_one(documento)
    mayorista_service.invalidar_cache()
    auditoria_service.registrar(db, usuario, "regla_mayorista", "crear", str(resultado.inserted_id), None, documento)
    return {"ok": True, "id": str(resultado.inserted_id)}


@router.put("/{regla_id}")
def editar_regla(regla_id: str, datos: EditarRegla, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(regla_id)
    antes = db.reglas_mayorista.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Regla no encontrada")
    cambios = datos.model_dump(exclude_unset=True)
    cambios = {k: v for k, v in cambios.items() if v is not None}
    if not cambios:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar")
    if "contiene" in cambios:
        cambios["contiene"] = ", ".join(mayorista_service.palabras(cambios["contiene"]))
    despues = {**antes, **cambios}
    _verificar_duplicado(despues, excluir=identificador)
    cambios["actualizado_en"] = datetime.now(timezone.utc)
    db.reglas_mayorista.update_one({"_id": identificador}, {"$set": cambios})
    mayorista_service.invalidar_cache()
    auditoria_service.registrar(db, usuario, "regla_mayorista", "editar", regla_id, antes, despues)
    return {"ok": True}


@router.delete("/{regla_id}")
def eliminar_regla(regla_id: str, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(regla_id)
    antes = db.reglas_mayorista.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Regla no encontrada")
    db.reglas_mayorista.delete_one({"_id": identificador})
    mayorista_service.invalidar_cache()
    auditoria_service.registrar(db, usuario, "regla_mayorista", "eliminar", regla_id, antes, None)
    return {"ok": True}


@router.post("/{regla_id}/quitar-precios-manuales")
def quitar_precios_manuales(regla_id: str, datos: QuitarManuales, usuario: dict = Depends(verificar_admin)):
    """Borra el precio mayorista manual de los productos que toca la regla,
    para que pasen a usar la regla. Sin ``aplicar`` sólo cuenta."""
    identificador = _oid(regla_id)
    regla = db.reglas_mayorista.find_one({"_id": identificador})
    if not regla:
        raise HTTPException(status_code=404, detail="Regla no encontrada")
    candidata = {**regla, "activo": True}
    productos = [
        p for p in _productos_de_marca(regla.get("marca", ""))
        if p.get("precio_mayorista") is not None and mayorista_service.coincide(candidata, p)
    ]
    respuesta = {"productos": len(productos), "aplicado": False}
    if datos.aplicar and productos:
        ids = [p["_id"] for p in productos]
        db.productos.update_many({"_id": {"$in": ids}}, {"$set": {"precio_mayorista": None}})
        auditoria_service.registrar(
            db, usuario, "regla_mayorista", "quitar_precios_manuales", regla_id, None, None,
            extra={"productos": len(ids), "codigos": [p.get("codigo") for p in productos[:50]]},
        )
        respuesta["aplicado"] = True
    return respuesta
