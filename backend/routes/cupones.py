from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi import HTTPException

from database.mongodb import db

from models.cupon import Cupon
from services.security_service import verificar_admin


router = APIRouter(
    prefix="/cupones",
    tags=["Cupones"]
)


# ==========================================
# LISTAR CUPONES
# ==========================================

@router.get("/", dependencies=[Depends(verificar_admin)])
def listar_cupones():

    resultado = []

    for cupon in db.cupones.find():

        cupon["_id"] = str(
            cupon["_id"]
        )

        resultado.append(
            cupon
        )

    return resultado


# ==========================================
# CREAR CUPON
# ==========================================

@router.post("/")
def crear_cupon(
    cupon: Cupon,
    _: dict = Depends(verificar_admin)
):

    existente = db.cupones.find_one(
        {
            "codigo":
            cupon.codigo
        }
    )

    if existente:

        raise HTTPException(
            status_code=400,
            detail="El cupón ya existe"
        )

    db.cupones.insert_one(
        cupon.model_dump()
    )

    return {
        "ok": True
    }


# ==========================================
# ELIMINAR CUPON
# ==========================================

@router.delete("/{codigo}")
def eliminar_cupon(
    codigo: str,
    _: dict = Depends(verificar_admin)
):

    resultado = db.cupones.delete_one(
        {
            "codigo":
            codigo
        }
    )

    if resultado.deleted_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Cupón no encontrado"
        )

    return {
        "ok": True
    }


# ==========================================
# VALIDAR CUPON
# ==========================================

@router.post("/validar/{codigo}")
def validar_cupon(
    codigo: str
):

    cupon = db.cupones.find_one(
        {
            "codigo":
            codigo
        }
    )

    if not cupon:

        raise HTTPException(
            status_code=404,
            detail="Cupón inexistente"
        )

    if not cupon["activo"]:

        raise HTTPException(
            status_code=400,
            detail="Cupón inactivo"
        )

    ahora = datetime.now()

    if ahora < cupon["fecha_inicio"]:

        raise HTTPException(
            status_code=400,
            detail="Cupón aún no disponible"
        )

    if ahora > cupon["fecha_fin"]:

        raise HTTPException(
            status_code=400,
            detail="Cupón vencido"
        )

    if (
        cupon["usos_maximos"] > 0
        and
        cupon["usos_actuales"] >= cupon["usos_maximos"]
    ):

        raise HTTPException(
            status_code=400,
            detail="Cupón agotado"
        )

    return {

        "ok": True,

        "codigo":
        cupon["codigo"],

        "tipo":
        cupon["tipo"],

        "valor":
        cupon["valor"]
    }
    # ==========================================
# OBTENER CUPON
# ==========================================

@router.get("/{codigo}")
def obtener_cupon(
    codigo: str,
    _: dict = Depends(verificar_admin)
):

    cupon = db.cupones.find_one(
        {
            "codigo": codigo
        }
    )

    if not cupon:

        raise HTTPException(
            status_code=404,
            detail="Cupón no encontrado"
        )

    cupon["_id"] = str(
        cupon["_id"]
    )

    return cupon
    # ==========================================
# ACTUALIZAR CUPON
# ==========================================

@router.put("/{codigo}")
def actualizar_cupon(
    codigo: str,
    cupon: Cupon,
    _: dict = Depends(verificar_admin)
):

    resultado = db.cupones.update_one(

        {
            "codigo": codigo
        },

        {
            "$set":
            cupon.model_dump()
        }
    )

    if resultado.matched_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Cupón no encontrado"
        )

    return {
        "ok": True,
        "mensaje": "Cupón actualizado"
    }
    
