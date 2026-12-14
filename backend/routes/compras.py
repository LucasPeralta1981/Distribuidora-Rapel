from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database.mongodb import db
from services.security_service import verificar_admin


router = APIRouter(
    prefix="/compras",
    tags=["Compras a proveedor"],
    dependencies=[Depends(verificar_admin)],
)


class ItemCompra(BaseModel):
    codigo: str = Field(min_length=1)
    cantidad: int = Field(gt=0)
    costo_unitario: float | None = Field(default=None, ge=0)


class CrearCompra(BaseModel):
    proveedor: str = ""
    comprobante: str = ""
    nota: str = ""
    items: list[ItemCompra] = Field(min_length=1, max_length=500)


@router.get("/")
def listar_compras():
    resultado = []
    for compra in db.compras_proveedor.find().sort("fecha", -1).limit(100):
        compra["_id"] = str(compra["_id"])
        resultado.append(compra)
    return resultado


@router.post("/", status_code=201)
def registrar_compra(compra: CrearCompra):
    """Carga una compra al proveedor y suma las unidades al stock."""
    codigos = [item.codigo.strip() for item in compra.items]
    existentes = {
        producto["codigo"]: producto
        for producto in db.productos.find(
            {"codigo": {"$in": codigos}},
            {"codigo": 1, "nombre": 1, "stock": 1},
        )
    }
    faltantes = [codigo for codigo in codigos if codigo not in existentes]
    if faltantes:
        raise HTTPException(
            status_code=404,
            detail="Estos códigos no existen en el catálogo: " + ", ".join(faltantes[:20]),
        )

    items = []
    total = 0.0
    for item in compra.items:
        codigo = item.codigo.strip()
        db.productos.update_one({"codigo": codigo}, {"$inc": {"stock": item.cantidad}})
        if item.costo_unitario is not None:
            total += item.costo_unitario * item.cantidad
        items.append({
            "codigo": codigo,
            "nombre": existentes[codigo].get("nombre", ""),
            "cantidad": item.cantidad,
            "costo_unitario": item.costo_unitario,
        })

    documento = {
        "proveedor": compra.proveedor.strip(),
        "comprobante": compra.comprobante.strip(),
        "nota": compra.nota.strip(),
        "items": items,
        "total": round(total, 2),
        "fecha": datetime.now(timezone.utc),
    }
    resultado = db.compras_proveedor.insert_one(documento)
    documento["_id"] = str(resultado.inserted_id)
    return documento
