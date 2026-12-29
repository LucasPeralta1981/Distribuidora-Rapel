import cloudinary
import cloudinary.uploader

from dotenv import load_dotenv
import os

load_dotenv()

cloudinary.config(
    cloud_name=os.getenv(
        "CLOUDINARY_CLOUD_NAME"
    ),
    api_key=os.getenv(
        "CLOUDINARY_API_KEY"
    ),
    api_secret=os.getenv(
        "CLOUDINARY_API_SECRET"
    )
)


def subir_imagen(
    archivo
):

    resultado = cloudinary.uploader.upload(
        archivo
    )

    return resultado["secure_url"]


def subir_comprobante(contenido, es_pdf=False):
    """Comprobante de un gasto (admin-hoy). Las fotos van como imagen; los PDF
    como archivo "raw" (Cloudinary bloquea por defecto la entrega de PDF como imagen)."""
    opciones = {"folder": "rapel/gastos"}
    if es_pdf:
        opciones.update({"resource_type": "raw", "format": "pdf"})
    resultado = cloudinary.uploader.upload(contenido, **opciones)
    return resultado["secure_url"]
