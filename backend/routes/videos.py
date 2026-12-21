"""Videos de uso y presentación de productos (enlaces de YouTube).

El administrador carga título + enlace; la tienda muestra la miniatura de
YouTube y recién carga el reproductor cuando el visitante hace clic.
"""

import re
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database.mongodb import db
from services.security_service import verificar_admin


router = APIRouter(
    prefix="/videos",
    tags=["Videos"]
)

MAXIMO_VIDEOS = 60

_PATRONES_YOUTUBE = (
    r"(?:https?://)?(?:www\.|m\.)?youtube\.com/watch\?(?:[^#\s]*&)?v=([A-Za-z0-9_-]{11})",
    r"(?:https?://)?(?:www\.|m\.)?youtube\.com/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})",
    r"(?:https?://)?youtu\.be/([A-Za-z0-9_-]{11})",
    r"(?:https?://)?(?:www\.)?youtube-nocookie\.com/embed/([A-Za-z0-9_-]{11})",
)


class CrearVideo(BaseModel):
    titulo: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=5, max_length=300)
    descripcion: str = Field(default="", max_length=300)


def extraer_id_youtube(url: str) -> str:
    texto = (url or "").strip()
    for patron in _PATRONES_YOUTUBE:
        coincidencia = re.match(patron, texto)
        if coincidencia:
            return coincidencia.group(1)
    raise HTTPException(
        status_code=400,
        detail="Pegá un enlace de YouTube válido (por ejemplo https://www.youtube.com/watch?v=XXXXXXXXXXX o https://youtu.be/XXXXXXXXXXX).",
    )


def _serializar(video: dict) -> dict:
    creado = video.get("creado")
    return {
        "id": str(video["_id"]),
        "titulo": video.get("titulo", ""),
        "descripcion": video.get("descripcion", ""),
        "youtube_id": video.get("youtube_id", ""),
        "url": f"https://www.youtube.com/watch?v={video.get('youtube_id', '')}",
        "miniatura": f"https://i.ytimg.com/vi/{video.get('youtube_id', '')}/hqdefault.jpg",
        "orden": video.get("orden", 0),
        "creado": creado.isoformat() if isinstance(creado, datetime) else creado,
    }


@router.get("/")
def listar_videos():
    videos = db.videos.find({}).sort([("orden", 1), ("creado", -1)])
    return [_serializar(video) for video in videos]


@router.post("/", status_code=201)
def crear_video(datos: CrearVideo, _: dict = Depends(verificar_admin)):
    titulo = datos.titulo.strip()
    if not titulo:
        raise HTTPException(status_code=400, detail="El título no puede quedar vacío.")
    youtube_id = extraer_id_youtube(datos.url)

    if db.videos.count_documents({}) >= MAXIMO_VIDEOS:
        raise HTTPException(status_code=400, detail=f"Se admiten hasta {MAXIMO_VIDEOS} videos.")
    if db.videos.find_one({"youtube_id": youtube_id}):
        raise HTTPException(status_code=409, detail="Ese video ya está cargado.")

    ultimo = db.videos.find_one({}, sort=[("orden", -1)])
    documento = {
        "titulo": titulo,
        "descripcion": datos.descripcion.strip(),
        "youtube_id": youtube_id,
        "orden": (ultimo.get("orden", 0) + 1) if ultimo else 0,
        "creado": datetime.now(timezone.utc),
    }
    resultado = db.videos.insert_one(documento)
    documento["_id"] = resultado.inserted_id
    return {"ok": True, "video": _serializar(documento)}


@router.delete("/{video_id}")
def eliminar_video(video_id: str, _: dict = Depends(verificar_admin)):
    try:
        identificador = ObjectId(video_id)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=404, detail="Video no encontrado")
    resultado = db.videos.delete_one({"_id": identificador})
    if resultado.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Video no encontrado")
    return {"ok": True, "mensaje": "Video eliminado"}
