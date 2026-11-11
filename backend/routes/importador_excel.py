from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from services.excel_service import (
    MAXIMO_BYTES_ARCHIVO,
    importar_productos_excel,
    previsualizar_productos_excel,
)
from services.security_service import verificar_admin


router = APIRouter(
    prefix="/excel",
    tags=["Importador Excel"],
    dependencies=[Depends(verificar_admin)],
)


async def _leer_archivo(archivo: UploadFile):
    nombre = archivo.filename or ""
    extension = nombre.lower().rsplit(".", 1)[-1] if "." in nombre else ""
    if extension not in {"csv", "xlsx"}:
        raise HTTPException(status_code=415, detail="Usá un archivo CSV o Excel .xlsx.")

    contenido = await archivo.read(MAXIMO_BYTES_ARCHIVO + 1)
    if len(contenido) > MAXIMO_BYTES_ARCHIVO:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 4 MB.")
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")
    return contenido, nombre


@router.post("/previsualizar")
async def previsualizar(archivo: UploadFile = File(...)):
    contenido, nombre = await _leer_archivo(archivo)
    return previsualizar_productos_excel(contenido, nombre)


@router.post("/importar")
async def importar(archivo: UploadFile = File(...)):
    contenido, nombre = await _leer_archivo(archivo)
    resultado = importar_productos_excel(contenido, nombre)
    if resultado["errores"]:
        raise HTTPException(
            status_code=422,
            detail={
                "mensaje": "Corregí las filas marcadas antes de importar.",
                "errores": resultado["errores"],
            },
        )
    return {
        "productos_importados": resultado["productos_importados"],
        "total_filas": resultado["total_filas"],
    }
