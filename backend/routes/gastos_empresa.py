"""Gastos de la empresa (admin-hoy): carga, gastos fijos mensuales, resumen,
exportación para el contador y resultado estimado del mes. Sólo admin.

Ver services/gastos_empresa_service.py para el modelo de datos.
"""

from datetime import date, datetime, time, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services import auditoria_service, gastos_empresa_service as gs
from services.security_service import verificar_admin

router = APIRouter(prefix="/gastos-empresa", tags=["Gastos de la empresa"], dependencies=[Depends(verificar_admin)])

MAXIMO_COMPROBANTE = 8 * 1024 * 1024
TIPOS_IMAGEN = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}


def _ahora():
    return datetime.now(timezone.utc)


def _mes_actual() -> str:
    # Mes en hora de Argentina (UTC-3), no del servidor.
    from datetime import timedelta
    ahora = datetime.now(timezone.utc) - timedelta(hours=3)
    return f"{ahora.year:04d}-{ahora.month:02d}"


def _mes(mes: str | None) -> str:
    mes = (mes or "").strip() or _mes_actual()
    if not gs.mes_valido(mes):
        raise HTTPException(status_code=400, detail="Mes inválido (AAAA-MM).")
    return mes


def _oid(valor: str) -> ObjectId:
    try:
        return ObjectId(str(valor))
    except Exception as error:
        raise HTTPException(status_code=400, detail="Gasto inválido") from error


# ------------------------------------------
# Categorías
# ------------------------------------------

def categorias() -> list[dict]:
    try:
        documento = db.configuracion.find_one({"_id": gs.ID_CONFIG_CATEGORIAS})
    except Exception:
        documento = None
    lista = (documento or {}).get("categorias") if isinstance(documento, dict) else None
    if not isinstance(lista, list) or not lista:
        return [dict(c, activa=True) for c in gs.CATEGORIAS_INICIALES]
    return [{"id": c.get("id"), "nombre": c.get("nombre"), "activa": c.get("activa", True) is not False}
            for c in lista if isinstance(c, dict) and c.get("id")]


@router.get("/categorias")
def listar_categorias():
    return {"categorias": categorias()}


class Categorias(BaseModel):
    categorias: list[dict] = Field(min_length=1, max_length=60)


@router.put("/categorias")
def guardar_categorias(datos: Categorias, usuario: dict = Depends(verificar_admin)):
    actuales = categorias()
    en_uso = set(db.gastos_empresa.distinct("categoria")) if hasattr(db.gastos_empresa, "distinct") else set()
    try:
        nuevas = gs.normalizar_categorias(datos.categorias, actuales, en_uso)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    db.configuracion.update_one({"_id": gs.ID_CONFIG_CATEGORIAS},
                                {"$set": {"categorias": nuevas, "actualizado": _ahora()}}, upsert=True)
    auditoria_service.registrar(db, usuario, "gasto", "categorias", "categorias",
                                {"categorias": [c["nombre"] for c in actuales]},
                                {"categorias": [c["nombre"] for c in nuevas]})
    return {"ok": True, "categorias": nuevas}


def _categoria_valida(categoria: str) -> str:
    categoria = (categoria or "").strip()
    validas = {c["id"] for c in categorias() if c["activa"]}
    if categoria not in validas:
        raise HTTPException(status_code=400, detail="Elegí una categoría válida.")
    return categoria


# ------------------------------------------
# Gastos
# ------------------------------------------

class Comprobante(BaseModel):
    model_config = ConfigDict(extra="ignore")
    url: str = Field(min_length=8, max_length=600)
    tipo: str = Field(default="imagen", max_length=10)
    nombre: str = Field(default="", max_length=200)


class GastoNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    fecha: date
    categoria: str = Field(min_length=1, max_length=60)
    proveedor: str = Field(default="", max_length=160)
    descripcion: str = Field(default="", max_length=300)
    importe_total: float = Field(gt=0, le=1_000_000_000)
    iva: float | None = Field(default=None, ge=0, le=1_000_000_000)
    medio_pago: str = Field(default="", max_length=30)
    comprobante: Comprobante | None = None
    fijo_mensual: bool = False


class GastoEdicion(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    fecha: date | None = None
    categoria: str | None = Field(default=None, min_length=1, max_length=60)
    proveedor: str | None = Field(default=None, max_length=160)
    descripcion: str | None = Field(default=None, max_length=300)
    importe_total: float | None = Field(default=None, gt=0, le=1_000_000_000)
    iva: float | None = Field(default=None, ge=0, le=1_000_000_000)
    quitar_iva: bool = False
    medio_pago: str | None = Field(default=None, max_length=30)
    comprobante: Comprobante | None = None
    quitar_comprobante: bool = False
    fijo_mensual: bool | None = None


def _validar_importes(total: float, iva) -> None:
    if iva is not None and iva >= total:
        raise HTTPException(status_code=400, detail="El IVA tiene que ser menor que el importe total.")


def _medio(valor: str) -> str:
    medio = (valor or "").strip().upper()
    if medio and medio not in gs.MEDIOS_PAGO:
        raise HTTPException(status_code=400, detail="Medio de pago inválido.")
    return medio


def _fecha(valor: date) -> datetime:
    return datetime.combine(valor, time())


def _serializar(gasto: dict) -> dict:
    resultado = dict(gasto)
    resultado["_id"] = str(resultado["_id"])
    for clave in ("fecha",):
        if isinstance(resultado.get(clave), datetime):
            resultado[clave] = resultado[clave].date().isoformat()
    for clave in ("creado_en", "actualizado_en", "baja_fecha"):
        if isinstance(resultado.get(clave), datetime):
            resultado[clave] = resultado[clave].isoformat()
    total = float(resultado.get("importe_total") or 0)
    iva = float(resultado.get("iva") or 0)
    resultado["neto"] = round(total - iva, 2)
    return resultado


def generar_fijos(hasta_mes: str, usuario=None) -> int:
    """Crea las copias de los gastos fijos que falten hasta ``hasta_mes``. Sin duplicar."""
    ahora = _ahora()
    generados = 0
    for plantilla in db.gastos_empresa.find({"fijo_mensual": True, "activo": {"$ne": False}}):
        existentes = {g.get("mes") for g in db.gastos_empresa.find(
            {"origen_fijo_id": str(plantilla["_id"])}, {"mes": 1})}
        for mes in gs.meses_a_generar(plantilla, existentes, hasta_mes):
            copia = gs.copia_para_mes(plantilla, mes, ahora)
            try:
                db.gastos_empresa.insert_one(copia)
                generados += 1
            except Exception:
                # Índice único (origen_fijo_id, mes): otra instancia ya lo generó.
                continue
    if generados and usuario is not None:
        auditoria_service.registrar(db, usuario, "gasto", "generar_fijos", hasta_mes, None, {"generados": generados})
    return generados


@router.get("/")
def listar(mes: str | None = None, incluir_bajas: bool = False, generar: bool = True,
           usuario: dict = Depends(verificar_admin)):
    mes = _mes(mes)
    generados = generar_fijos(min(mes, _mes_actual()), usuario) if generar else 0
    filtro = {"mes": mes}
    if not incluir_bajas:
        filtro["activo"] = {"$ne": False}
    gastos = list(db.gastos_empresa.find(filtro).sort("fecha", -1))
    cats = categorias()
    return {
        "mes": mes,
        "generados": generados,
        "gastos": [_serializar(g) for g in gastos],
        "resumen": gs.resumen_mes(gastos, cats),
        "categorias": cats,
        "medios_pago": [{"id": k, "nombre": v} for k, v in gs.MEDIOS_PAGO.items()],
    }


@router.post("/generar-fijos")
def boton_generar(mes: str | None = None, usuario: dict = Depends(verificar_admin)):
    return {"ok": True, "generados": generar_fijos(min(_mes(mes), _mes_actual()), usuario)}


@router.post("/", status_code=201)
def crear(datos: GastoNuevo, usuario: dict = Depends(verificar_admin)):
    _validar_importes(datos.importe_total, datos.iva)
    fecha = _fecha(datos.fecha)
    documento = {
        "fecha": fecha,
        "mes": gs.mes_de(fecha),
        "categoria": _categoria_valida(datos.categoria),
        "proveedor": datos.proveedor,
        "descripcion": datos.descripcion,
        "importe_total": round(datos.importe_total, 2),
        "iva": round(datos.iva, 2) if datos.iva else None,
        "medio_pago": _medio(datos.medio_pago),
        "comprobante": datos.comprobante.model_dump() if datos.comprobante else None,
        "fijo_mensual": datos.fijo_mensual,
        "activo": True,
        "creado_en": _ahora(),
        "creado_por": (usuario or {}).get("email", "") if isinstance(usuario, dict) else "",
    }
    resultado = db.gastos_empresa.insert_one(documento)
    auditoria_service.registrar(db, usuario, "gasto", "crear", str(resultado.inserted_id), None, documento)
    return {"ok": True, "id": str(resultado.inserted_id)}


@router.put("/{gasto_id}")
def editar(gasto_id: str, datos: GastoEdicion, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(gasto_id)
    antes = db.gastos_empresa.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    cambios = {}
    if datos.fecha is not None:
        cambios["fecha"] = _fecha(datos.fecha)
        cambios["mes"] = gs.mes_de(cambios["fecha"])
    if datos.categoria is not None:
        cambios["categoria"] = _categoria_valida(datos.categoria)
    for campo in ("proveedor", "descripcion"):
        if getattr(datos, campo) is not None:
            cambios[campo] = getattr(datos, campo)
    if datos.importe_total is not None:
        cambios["importe_total"] = round(datos.importe_total, 2)
    if datos.quitar_iva:
        cambios["iva"] = None
    elif datos.iva is not None:
        cambios["iva"] = round(datos.iva, 2) or None
    if datos.medio_pago is not None:
        cambios["medio_pago"] = _medio(datos.medio_pago)
    if datos.quitar_comprobante:
        cambios["comprobante"] = None
    elif datos.comprobante is not None:
        cambios["comprobante"] = datos.comprobante.model_dump()
    if datos.fijo_mensual is not None:
        if antes.get("origen_fijo_id") and datos.fijo_mensual:
            raise HTTPException(status_code=400, detail="Este gasto es una copia mensual: marcá como fijo el gasto original.")
        cambios["fijo_mensual"] = datos.fijo_mensual
    if not cambios:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar.")
    _validar_importes(cambios.get("importe_total", antes.get("importe_total") or 0),
                      cambios.get("iva", antes.get("iva")) if "iva" in cambios else antes.get("iva"))
    cambios["actualizado_en"] = _ahora()
    db.gastos_empresa.update_one({"_id": identificador}, {"$set": cambios})
    auditoria_service.registrar(db, usuario, "gasto", "editar", gasto_id, antes, {**antes, **cambios})
    return {"ok": True}


@router.delete("/{gasto_id}")
def dar_de_baja(gasto_id: str, motivo: str = Query(default="", max_length=300), usuario: dict = Depends(verificar_admin)):
    identificador = _oid(gasto_id)
    antes = db.gastos_empresa.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    cambios = {"activo": False, "baja_fecha": _ahora(), "baja_por": (usuario or {}).get("email", ""),
               "baja_motivo": motivo.strip()}
    db.gastos_empresa.update_one({"_id": identificador}, {"$set": cambios})
    auditoria_service.registrar(db, usuario, "gasto", "baja", gasto_id, {"activo": True}, {"activo": False},
                                motivo=motivo.strip() or None)
    return {"ok": True}


@router.post("/{gasto_id}/reactivar")
def reactivar(gasto_id: str, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(gasto_id)
    if not db.gastos_empresa.find_one({"_id": identificador}):
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    db.gastos_empresa.update_one({"_id": identificador}, {"$set": {"activo": True, "actualizado_en": _ahora()}})
    auditoria_service.registrar(db, usuario, "gasto", "reactivar", gasto_id, {"activo": False}, {"activo": True})
    return {"ok": True}


# ------------------------------------------
# Comprobante (foto o PDF a Cloudinary)
# ------------------------------------------

@router.post("/comprobante")
async def subir_comprobante(archivo: UploadFile = File(...)):
    contenido = await archivo.read(MAXIMO_COMPROBANTE + 1)
    if len(contenido) > MAXIMO_COMPROBANTE:
        raise HTTPException(status_code=413, detail="El archivo supera los 8 MB.")
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")
    es_pdf = contenido[:5] == b"%PDF-"
    tipo = (archivo.content_type or "").lower()
    if not es_pdf and tipo not in TIPOS_IMAGEN and not (archivo.filename or "").lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".heic")):
        raise HTTPException(status_code=400, detail="Subí una foto (JPG, PNG, WEBP) o un PDF.")
    from services.cloudinary_service import subir_comprobante as subir
    try:
        url = subir(contenido, es_pdf)
    except Exception as error:
        raise HTTPException(status_code=502, detail="No se pudo subir el comprobante. Probá de nuevo.") from error
    return {"ok": True, "url": url, "tipo": "pdf" if es_pdf else "imagen", "nombre": (archivo.filename or "")[:200]}


# ------------------------------------------
# Exportar para el contador
# ------------------------------------------

@router.get("/exportar")
def exportar(mes: str | None = None):
    mes = _mes(mes)
    gastos = list(db.gastos_empresa.find({"mes": mes, "activo": {"$ne": False}}))
    contenido = gs.csv_contador(gastos, categorias())
    return Response(content=contenido.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="gastos-{mes}.csv"'})


# ------------------------------------------
# Resultado estimado del mes (Resumen del panel)
# ------------------------------------------

def gastos_para_rentabilidad(filtro_extra: dict | None = None) -> list[dict]:
    """Gastos activos en el formato del cálculo de rentabilidad de Gestión."""
    filtro = {"activo": {"$ne": False}}
    filtro.update(filtro_extra or {})
    return [
        {"fecha": g.get("fecha"), "monto": g.get("importe_total"), "categoria": g.get("categoria") or "otros",
         "recurrente": False}
        for g in db.gastos_empresa.find(filtro, {"fecha": 1, "importe_total": 1, "categoria": 1})
    ]


@router.get("/resultado-mes")
def resultado_mes(mes: str | None = None, usuario: dict = Depends(verificar_admin)):
    from routes import gestion
    from services.gestion_service import rentabilidad_mensual

    mes = _mes(mes)
    generar_fijos(min(mes, _mes_actual()), usuario)
    pedidos = gestion._pedidos_desde(mes)
    inicio, fin = gs.rango_mes(mes)
    pedidos = [p for p in pedidos if isinstance(p.get("fecha"), datetime) and p["fecha"].replace(tzinfo=None) < fin]
    gastos = gastos_para_rentabilidad({"mes": mes}) + [g for g in db.gastos.find() if g]
    fila = rentabilidad_mensual(pedidos, gastos, gestion._costos(pedidos), [mes])["meses"][0]
    gastos_mes = list(db.gastos_empresa.find({"mes": mes, "activo": {"$ne": False}}, {"importe_total": 1, "iva": 1}))
    iva_credito = round(sum(float(g.get("iva") or 0) for g in gastos_mes), 2)
    resultado = round(fila["ventas"] - fila["costo_mercaderia"] - fila["gastos"], 2)
    return {
        "mes": mes,
        "pedidos": fila["pedidos"],
        "ventas": fila["ventas"],
        "envios_cobrados": fila["envios"],
        "costo_mercaderia": fila["costo_mercaderia"],
        "cobertura_costo_pct": fila["cobertura_costo_pct"],
        "gastos": fila["gastos"],
        "iva_credito_fiscal_gastos": iva_credito,
        "resultado_estimado": resultado,
        "nota": ("Estimado: ventas = pedidos no cancelados del mes (con IVA, incluye envíos cobrados); "
                 "costo = costo de proveedor conocido de lo vendido (puede faltar en algunos productos); "
                 "gastos = cargados en Gastos (con IVA). No es un balance contable."),
    }
