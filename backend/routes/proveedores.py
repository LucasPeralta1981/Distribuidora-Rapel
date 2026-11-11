from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException

from database.mongodb import db
from models.proveedor import ActualizarProveedor, CrearProveedor
from services.security_service import verificar_admin


router = APIRouter(
    prefix="/proveedores",
    tags=["Proveedores"],
    dependencies=[Depends(verificar_admin)],
)


@router.get("/")
def listar_proveedores():
    resultado = []
    for proveedor in db.proveedores.find().sort("empresa", 1):
        proveedor["_id"] = str(proveedor["_id"])
        resultado.append(proveedor)
    return resultado


@router.post("/", status_code=201)
def crear_proveedor(proveedor: CrearProveedor):
    documento = proveedor.model_dump()
    documento["activo"] = True
    documento["creado_en"] = datetime.now(timezone.utc)
    guardado = db.proveedores.insert_one(documento)
    return {"ok": True, "id": str(guardado.inserted_id)}


@router.patch("/{proveedor_id}")
def actualizar_proveedor(proveedor_id: str, datos: ActualizarProveedor):
    try:
        identificador = ObjectId(proveedor_id)
    except Exception as error:
        raise HTTPException(status_code=400, detail="Proveedor inválido") from error

    cambios = datos.model_dump(exclude_unset=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar")

    cambios["actualizado_en"] = datetime.now(timezone.utc)
    resultado = db.proveedores.update_one(
        {"_id": identificador}, {"$set": cambios}
    )
    if resultado.matched_count == 0:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado")
    return {"ok": True}


@router.delete("/{proveedor_id}")
def desactivar_proveedor(proveedor_id: str):
    try:
        identificador = ObjectId(proveedor_id)
    except Exception as error:
        raise HTTPException(status_code=400, detail="Proveedor inválido") from error

    resultado = db.proveedores.update_one(
        {"_id": identificador},
        {"$set": {"activo": False, "actualizado_en": datetime.now(timezone.utc)}},
    )
    if resultado.matched_count == 0:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado")
    return {"ok": True, "activo": False}
