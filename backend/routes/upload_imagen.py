from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from services.cloudinary_service import (
    subir_imagen
)
from services.security_service import verificar_admin

router = APIRouter(
    prefix="/upload",
    tags=["Upload"]
)

MAXIMO_BYTES_IMAGEN = 4 * 1024 * 1024


@router.post("/imagen")
async def upload_imagen(
    archivo: UploadFile = File(...),
    _: dict = Depends(verificar_admin)
):

    contenido = await archivo.read(MAXIMO_BYTES_IMAGEN + 1)
    if len(contenido) > MAXIMO_BYTES_IMAGEN:
        raise HTTPException(status_code=413, detail="La imagen supera el límite de 4 MB.")
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")

    url = subir_imagen(
        contenido
    )

    return {
        "ok": True,
        "url": url
    }
