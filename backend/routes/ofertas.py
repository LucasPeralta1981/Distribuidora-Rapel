"""Ofertas del día / de temporada que se muestran en el inicio de la tienda.

Las imágenes se guardan dentro de MongoDB (colección ``ofertas``) porque en
producción no hay Cloudinary configurado. Al subirlas se convierten a WebP de
hasta 1600 px de ancho para que pesen poco.
"""

import io
import re
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from bson import Binary, ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from database.mongodb import db
from services import combo_service
from services.security_service import verificar_admin

try:
    from PIL import Image, ImageOps, UnidentifiedImageError
except ImportError:  # pragma: no cover - Pillow está en requirements.txt
    Image = None


router = APIRouter(
    prefix="/ofertas",
    tags=["Ofertas"]
)

MAXIMO_BYTES_IMAGEN = 4 * 1024 * 1024
ANCHO_MAXIMO = 1600
CALIDAD_WEBP = 82
MAXIMO_PIXELES = 40_000_000
TIPOS_PERMITIDOS = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
FORMATOS_PERMITIDOS = {"JPEG", "PNG", "WEBP"}
LARGO_MAXIMO_TITULO = 120
LARGO_MAXIMO_ENLACE = 300

# Argentina no tiene horario de verano: UTC-3 fijo (evita depender de tzdata).
ZONA_ARGENTINA = timezone(timedelta(hours=-3))

CAMPOS_SIN_IMAGEN = {"imagen": 0}


# ==========================================
# UTILIDADES
# ==========================================

def hoy_argentina() -> str:
    return datetime.now(ZONA_ARGENTINA).date().isoformat()


def _object_id(oferta_id: str) -> ObjectId:
    try:
        return ObjectId(oferta_id)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=404, detail="Oferta no encontrada")


def _limpiar_titulo(titulo: Optional[str]) -> Optional[str]:
    if titulo is None:
        return None
    titulo = titulo.strip()
    if len(titulo) > LARGO_MAXIMO_TITULO:
        raise HTTPException(status_code=400, detail=f"El título admite hasta {LARGO_MAXIMO_TITULO} caracteres.")
    return titulo or None


def _limpiar_enlace(enlace: Optional[str]) -> Optional[str]:
    """Sólo enlaces internos de la tienda, por ejemplo /productos/EMYH1350."""
    if enlace is None:
        return None
    enlace = enlace.strip()
    if not enlace:
        return None
    if (
        len(enlace) > LARGO_MAXIMO_ENLACE
        or not enlace.startswith("/")
        or enlace.startswith("//")
        or "\\" in enlace
        or re.search(r"\s", enlace)
    ):
        raise HTTPException(
            status_code=400,
            detail="El enlace debe ser una dirección interna de la tienda, por ejemplo /productos/EMYH1350.",
        )
    return enlace


def _limpiar_fecha(valor, campo: str) -> Optional[str]:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    valor = str(valor).strip()
    if not valor:
        return None
    try:
        return date.fromisoformat(valor[:10]).isoformat()
    except ValueError:
        raise HTTPException(status_code=400, detail=f"La fecha '{campo}' debe tener el formato AAAA-MM-DD.")


def _validar_rango(desde: Optional[str], hasta: Optional[str]):
    if desde and hasta and desde > hasta:
        raise HTTPException(status_code=400, detail="La fecha 'desde' no puede ser posterior a 'hasta'.")


def procesar_imagen(contenido: bytes) -> tuple[bytes, int, int]:
    """Valida la imagen y la devuelve como WebP de hasta 1600 px de ancho."""
    if Image is None:
        raise HTTPException(status_code=500, detail="El servidor no tiene Pillow instalado.")
    try:
        with Image.open(io.BytesIO(contenido)) as original:
            if original.format not in FORMATOS_PERMITIDOS:
                raise HTTPException(status_code=400, detail="Sólo se aceptan imágenes JPG, PNG o WebP.")
            if original.width * original.height > MAXIMO_PIXELES:
                raise HTTPException(status_code=400, detail="La imagen tiene demasiados píxeles.")
            imagen = ImageOps.exif_transpose(original)
            imagen.load()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(status_code=400, detail="El archivo no es una imagen válida.")

    tiene_transparencia = imagen.mode in ("RGBA", "LA") or (
        imagen.mode == "P" and "transparency" in imagen.info
    )
    imagen = imagen.convert("RGBA" if tiene_transparencia else "RGB")

    if imagen.width > ANCHO_MAXIMO:
        alto = max(1, round(imagen.height * ANCHO_MAXIMO / imagen.width))
        imagen = imagen.resize((ANCHO_MAXIMO, alto), Image.LANCZOS)

    salida = io.BytesIO()
    imagen.save(salida, format="WEBP", quality=CALIDAD_WEBP, method=4)
    return salida.getvalue(), imagen.width, imagen.height


def _url_imagen(oferta: dict) -> str:
    version = oferta.get("version") or ""
    sufijo = f"?v={version}" if version else ""
    return f"/ofertas/{oferta['_id']}/imagen{sufijo}"


def _serializar(oferta: dict, admin: bool = False) -> dict:
    resultado = {
        "id": str(oferta["_id"]),
        "titulo": oferta.get("titulo"),
        "enlace": oferta.get("enlace"),
        "orden": oferta.get("orden", 0),
        "imagen_url": _url_imagen(oferta),
        "ancho": oferta.get("ancho"),
        "alto": oferta.get("alto"),
    }
    if admin:
        creada = oferta.get("creada")
        resultado.update({
            "activa": bool(oferta.get("activa", True)),
            "desde": oferta.get("desde"),
            "hasta": oferta.get("hasta"),
            "content_type": oferta.get("content_type"),
            "tamano_bytes": oferta.get("tamano_bytes"),
            "creada": creada.isoformat() if isinstance(creada, datetime) else creada,
            "opciones": combo_service.opciones_admin(db, oferta),
        })
    else:
        resultado["opciones"] = combo_service.opciones_publicas(db, oferta)
    return resultado


def filtro_vigentes(hoy: Optional[str] = None) -> dict:
    hoy = hoy or hoy_argentina()
    return {
        "activa": True,
        "$and": [
            {"$or": [{"desde": None}, {"desde": {"$lte": hoy}}]},
            {"$or": [{"hasta": None}, {"hasta": {"$gte": hoy}}]},
        ],
    }


# ==========================================
# PÚBLICO
# ==========================================

@router.get("/")
def listar_ofertas_publicas():
    ofertas = db.ofertas.find(filtro_vigentes(), CAMPOS_SIN_IMAGEN).sort([("orden", 1), ("creada", -1)])
    return [_serializar(oferta) for oferta in ofertas]


# ==========================================
# ADMIN: LISTAR (va antes de /{oferta_id} para que no choque)
# ==========================================

@router.get("/admin")
def listar_ofertas_admin(_: dict = Depends(verificar_admin)):
    ofertas = db.ofertas.find({}, CAMPOS_SIN_IMAGEN).sort([("orden", 1), ("creada", -1)])
    return [_serializar(oferta, admin=True) for oferta in ofertas]


@router.get("/{oferta_id}/imagen")
def obtener_imagen_oferta(oferta_id: str):
    oferta = db.ofertas.find_one(
        {"_id": _object_id(oferta_id)},
        {"imagen": 1, "content_type": 1, "version": 1},
    )
    if not oferta or not oferta.get("imagen"):
        raise HTTPException(status_code=404, detail="Imagen no encontrada")

    version = oferta.get("version") or oferta_id
    return Response(
        content=bytes(oferta["imagen"]),
        media_type=oferta.get("content_type") or "image/webp",
        headers={
            # La imagen de una oferta no cambia nunca: si se sube otra, es otra oferta.
            "Cache-Control": "public, max-age=31536000, immutable",
            "ETag": f'"{version}"',
        },
    )


# ==========================================
# ADMIN: CREAR
# ==========================================

@router.post("/")
async def crear_oferta(
    archivo: UploadFile = File(...),
    titulo: Optional[str] = Form(None),
    enlace: Optional[str] = Form(None),
    desde: Optional[str] = Form(None),
    hasta: Optional[str] = Form(None),
    activa: bool = Form(True),
    orden: Optional[int] = Form(None),
    _: dict = Depends(verificar_admin),
):
    tipo = (archivo.content_type or "").lower()
    if tipo and tipo not in TIPOS_PERMITIDOS:
        raise HTTPException(status_code=400, detail="Sólo se aceptan imágenes JPG, PNG o WebP.")

    contenido = await archivo.read(MAXIMO_BYTES_IMAGEN + 1)
    if len(contenido) > MAXIMO_BYTES_IMAGEN:
        raise HTTPException(status_code=413, detail="La imagen supera el límite de 4 MB.")
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")

    titulo = _limpiar_titulo(titulo)
    enlace = _limpiar_enlace(enlace)
    desde = _limpiar_fecha(desde, "desde")
    hasta = _limpiar_fecha(hasta, "hasta")
    _validar_rango(desde, hasta)

    imagen_webp, ancho, alto = procesar_imagen(contenido)

    if orden is None:
        ultima = db.ofertas.find_one({}, {"orden": 1}, sort=[("orden", -1)])
        orden = (int(ultima.get("orden", 0)) + 1) if ultima else 0

    ahora = datetime.now(timezone.utc)
    documento = {
        "titulo": titulo,
        "enlace": enlace,
        "imagen": Binary(imagen_webp),
        "content_type": "image/webp",
        "ancho": ancho,
        "alto": alto,
        "tamano_bytes": len(imagen_webp),
        "activa": bool(activa),
        "orden": int(orden),
        "desde": desde,
        "hasta": hasta,
        "creada": ahora,
        "version": format(int(ahora.timestamp() * 1000), "x"),
    }
    resultado = db.ofertas.insert_one(documento)
    documento["_id"] = resultado.inserted_id

    return {"ok": True, "oferta": _serializar(documento, admin=True)}


# ==========================================
# ADMIN: REORDENAR
# ==========================================

class ReordenarOfertas(BaseModel):
    ids: list[str] = Field(..., min_length=1, max_length=200)


@router.put("/orden")
def reordenar_ofertas(datos: ReordenarOfertas, _: dict = Depends(verificar_admin)):
    for posicion, oferta_id in enumerate(datos.ids):
        db.ofertas.update_one({"_id": _object_id(oferta_id)}, {"$set": {"orden": posicion}})
    return {"ok": True}


# ==========================================
# ADMIN: EDITAR
# ==========================================

class ActualizarOferta(BaseModel):
    titulo: Optional[str] = None
    enlace: Optional[str] = None
    activa: Optional[bool] = None
    orden: Optional[int] = None
    desde: Optional[str] = None
    hasta: Optional[str] = None


@router.patch("/{oferta_id}")
def actualizar_oferta(
    oferta_id: str,
    datos: ActualizarOferta,
    _: dict = Depends(verificar_admin),
):
    _id = _object_id(oferta_id)
    cambios = datos.model_dump(exclude_unset=True)

    actualizacion = {}
    if "titulo" in cambios:
        actualizacion["titulo"] = _limpiar_titulo(cambios["titulo"])
    if "enlace" in cambios:
        actualizacion["enlace"] = _limpiar_enlace(cambios["enlace"])
    if "activa" in cambios:
        if cambios["activa"] is None:
            raise HTTPException(status_code=400, detail="'activa' debe ser true o false.")
        actualizacion["activa"] = bool(cambios["activa"])
    if "orden" in cambios:
        if cambios["orden"] is None:
            raise HTTPException(status_code=400, detail="'orden' debe ser un número.")
        actualizacion["orden"] = int(cambios["orden"])
    if "desde" in cambios:
        actualizacion["desde"] = _limpiar_fecha(cambios["desde"], "desde")
    if "hasta" in cambios:
        actualizacion["hasta"] = _limpiar_fecha(cambios["hasta"], "hasta")

    if not actualizacion:
        raise HTTPException(status_code=400, detail="No se indicó ningún cambio.")

    actual = db.ofertas.find_one({"_id": _id}, CAMPOS_SIN_IMAGEN)
    if not actual:
        raise HTTPException(status_code=404, detail="Oferta no encontrada")

    _validar_rango(
        actualizacion.get("desde", actual.get("desde")),
        actualizacion.get("hasta", actual.get("hasta")),
    )

    db.ofertas.update_one({"_id": _id}, {"$set": actualizacion})
    actual.update(actualizacion)
    return {"ok": True, "oferta": _serializar(actual, admin=True)}


# ==========================================
# ADMIN: OPCIONES DE COMPRA (combos con precio final)
# ==========================================

class ItemOpcionCompra(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=80)
    cantidad: int = Field(1, ge=1, le=combo_service.MAXIMO_CANTIDAD_ITEM)


class OpcionCompra(BaseModel):
    id: Optional[str] = Field(None, max_length=40)
    nombre: str = Field(..., max_length=200)
    items: list[ItemOpcionCompra] = Field(default_factory=list, max_length=combo_service.MAXIMO_ITEMS)
    precio: float
    hasta: Optional[str] = None


class OpcionesCompra(BaseModel):
    opciones: list[OpcionCompra] = Field(default_factory=list, max_length=combo_service.MAXIMO_OPCIONES)


@router.put("/{oferta_id}/opciones")
def guardar_opciones_compra(
    oferta_id: str,
    datos: OpcionesCompra,
    _: dict = Depends(verificar_admin),
):
    """Reemplaza las opciones de compra de la oferta (0 a 10)."""
    _id = _object_id(oferta_id)
    actual = db.ofertas.find_one({"_id": _id}, CAMPOS_SIN_IMAGEN)
    if not actual:
        raise HTTPException(status_code=404, detail="Oferta no encontrada")
    try:
        opciones = combo_service.normalizar_opciones(
            db, [o.model_dump() for o in datos.opciones], actual.get("opciones")
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    db.ofertas.update_one({"_id": _id}, {"$set": {"opciones": opciones}})
    actual["opciones"] = opciones
    return {"ok": True, "oferta": _serializar(actual, admin=True)}


# ==========================================
# ADMIN: BORRAR
# ==========================================

@router.delete("/{oferta_id}")
def eliminar_oferta(oferta_id: str, _: dict = Depends(verificar_admin)):
    resultado = db.ofertas.delete_one({"_id": _object_id(oferta_id)})
    if resultado.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Oferta no encontrada")
    return {"ok": True}
