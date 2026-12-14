from fastapi import APIRouter, Depends
from fastapi import HTTPException

from database.mongodb import db

from models.categoria import Categoria
from services.security_service import verificar_admin

router = APIRouter(
    prefix="/categorias",
    tags=["Categorías"]
)


# ==========================
# LISTAR
# ==========================

@router.get("/")
def listar_categorias():

    categorias = []

    for categoria in db.categorias.find():

        categoria["_id"] = str(
            categoria["_id"]
        )

        categorias.append(
            categoria
        )

    return categorias


# ==========================
# CREAR
# ==========================

@router.post("/")
def crear_categoria(
    categoria: Categoria,
    _: dict = Depends(verificar_admin)
):

    existente = db.categorias.find_one(
        {
            "nombre": categoria.nombre
        }
    )

    if existente:

        raise HTTPException(
            status_code=400,
            detail="La categoría ya existe"
        )

    resultado = db.categorias.insert_one(
        categoria.model_dump()
    )

    return {

        "ok": True,

        "mensaje":
        "Categoría creada",

        "id":
        str(
            resultado.inserted_id
        )
    }


# ==========================
# ELIMINAR
# ==========================

@router.delete("/{nombre}")
def eliminar_categoria(
    nombre: str,
    _: dict = Depends(verificar_admin)
):

    productos = db.productos.count_documents(
        {
            "categoria": nombre
        }
    )

    if productos > 0:

        raise HTTPException(
            status_code=400,
            detail="La categoría posee productos asociados"
        )

    resultado = db.categorias.delete_one(
        {
            "nombre": nombre
        }
    )

    if resultado.deleted_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Categoría no encontrada"
        )

    return {

        "ok": True,

        "mensaje":
        "Categoría eliminada"
    }
    
