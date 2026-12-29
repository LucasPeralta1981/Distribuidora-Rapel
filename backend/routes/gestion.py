"""Etapa 3: gastos, rentabilidad mensual y proyección de ventas (solo admin)."""

from collections import defaultdict
from datetime import date, datetime, time, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services import auditoria_service
from services.gestion_service import (
    CATEGORIAS_GASTO,
    costos_por_codigo,
    gasto_en_mes,
    mes_de,
    meses_hasta,
    pedido_cuenta_como_venta,
    proyectar,
    rentabilidad_mensual,
    sumar_meses,
)
from services.security_service import verificar_admin

router_gastos = APIRouter(prefix="/gastos", tags=["Gastos"], dependencies=[Depends(verificar_admin)])
router = APIRouter(prefix="/gestion", tags=["Gestión"], dependencies=[Depends(verificar_admin)])


class GastoBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    categoria: str = Field(min_length=1, max_length=30)
    descripcion: str = Field(default="", max_length=200)
    monto: float = Field(gt=0, le=1_000_000_000)
    fecha: date
    recurrente: bool = False
    hasta: date | None = None
    nota: str = Field(default="", max_length=1000)


class EditarGasto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    categoria: str | None = Field(default=None, min_length=1, max_length=30)
    descripcion: str | None = Field(default=None, max_length=200)
    monto: float | None = Field(default=None, gt=0, le=1_000_000_000)
    fecha: date | None = None
    recurrente: bool | None = None
    hasta: date | None = None
    nota: str | None = Field(default=None, max_length=1000)


def _categoria(valor: str) -> str:
    categoria = valor.strip().lower()
    if categoria not in CATEGORIAS_GASTO:
        raise HTTPException(status_code=400, detail=f"Categoría inválida ({', '.join(CATEGORIAS_GASTO)}).")
    return categoria


def _a_datetime(valor):
    return datetime.combine(valor, time()) if isinstance(valor, date) and not isinstance(valor, datetime) else valor


def _serializar(documento: dict) -> dict:
    resultado = dict(documento)
    resultado["_id"] = str(resultado["_id"])
    for clave in ("fecha", "hasta", "creado_en", "actualizado_en"):
        valor = resultado.get(clave)
        if isinstance(valor, datetime):
            resultado[clave] = valor.date().isoformat() if clave in ("fecha", "hasta") else valor.isoformat()
    return resultado


def _oid(valor):
    try:
        return ObjectId(valor)
    except Exception as error:
        raise HTTPException(status_code=400, detail="Gasto inválido") from error


# ==========================================
# GASTOS (CRUD)
# ==========================================

@router_gastos.get("/categorias")
def categorias_gasto():
    return list(CATEGORIAS_GASTO)


@router_gastos.get("/")
def listar_gastos(categoria: str | None = None, desde: date | None = None, hasta: date | None = None,
                  limite: int = Query(default=500, ge=1, le=2000)):
    filtro: dict = {}
    if categoria:
        filtro["categoria"] = _categoria(categoria)
    if desde or hasta:
        rango = {}
        if desde:
            rango["$gte"] = _a_datetime(desde)
        if hasta:
            rango["$lte"] = _a_datetime(hasta)
        # Los recurrentes empiezan antes y siguen valiendo: se incluyen siempre.
        filtro["$or"] = [{"fecha": rango}, {"recurrente": True}]
    return [_serializar(g) for g in db.gastos.find(filtro).sort("fecha", -1).limit(limite)]


@router_gastos.post("/", status_code=201)
def crear_gasto(datos: GastoBase, usuario: dict = Depends(verificar_admin)):
    if datos.hasta and datos.hasta < datos.fecha:
        raise HTTPException(status_code=400, detail="La fecha 'hasta' no puede ser anterior a la fecha.")
    documento = datos.model_dump()
    documento["categoria"] = _categoria(datos.categoria)
    documento["fecha"] = _a_datetime(datos.fecha)
    documento["hasta"] = _a_datetime(datos.hasta) if datos.recurrente and datos.hasta else None
    documento["creado_en"] = datetime.now(timezone.utc)
    documento["creado_por"] = usuario.get("email", "") if isinstance(usuario, dict) else ""
    resultado = db.gastos.insert_one(documento)
    auditoria_service.registrar(db, usuario, "gasto", "crear", str(resultado.inserted_id), None, documento)
    return {"ok": True, "id": str(resultado.inserted_id)}


@router_gastos.put("/{gasto_id}")
def editar_gasto(gasto_id: str, datos: EditarGasto, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(gasto_id)
    antes = db.gastos.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    cambios = datos.model_dump(exclude_unset=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar")
    if "categoria" in cambios:
        cambios["categoria"] = _categoria(cambios["categoria"])
    for clave in ("fecha", "hasta"):
        if clave in cambios:
            cambios[clave] = _a_datetime(cambios[clave])
    cambios["actualizado_en"] = datetime.now(timezone.utc)
    db.gastos.update_one({"_id": identificador}, {"$set": cambios})
    auditoria_service.registrar(db, usuario, "gasto", "editar", gasto_id, antes, {**antes, **cambios})
    return {"ok": True}


@router_gastos.delete("/{gasto_id}")
def eliminar_gasto(gasto_id: str, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(gasto_id)
    antes = db.gastos.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    db.gastos.delete_one({"_id": identificador})
    auditoria_service.registrar(db, usuario, "gasto", "eliminar", gasto_id, antes, None)
    return {"ok": True}


# ==========================================
# RENTABILIDAD
# ==========================================

def _mes_actual() -> str:
    return mes_de(datetime.now())


def _pedidos_desde(primer_mes: str) -> list[dict]:
    anio, mes = (int(x) for x in primer_mes.split("-"))
    inicio = datetime(anio, mes, 1)
    return list(db.pedidos.find(
        {"fecha": {"$gte": inicio}},
        {"fecha": 1, "estado": 1, "total": 1, "subtotal": 1, "descuento": 1, "costo_envio": 1,
         "items": 1, "cliente_email": 1},
    ))


def _costos(pedidos: list[dict]) -> dict:
    codigos = {i.get("codigo") for p in pedidos for i in (p.get("items") or [])}
    productos = list(db.productos.find(
        {"$or": [{"codigo": {"$in": list(codigos)}}, {"maestro_codigo": {"$exists": True}}]},
        {"codigo": 1, "maestro_codigo": 1, "precio_costo": 1},
    ))
    ofertas = list(db.ofertas_proveedor.find(
        {"activo": {"$ne": False}, "costo": {"$gt": 0}}, {"producto_codigo": 1, "costo": 1, "activo": 1}
    ))
    return costos_por_codigo(productos, ofertas)


def _gastos_empresa() -> list[dict]:
    """admin-hoy: gastos cargados en la sección Gastos (colección gastos_empresa)."""
    return [
        {"fecha": g.get("fecha"), "monto": g.get("importe_total"), "categoria": g.get("categoria") or "otros",
         "recurrente": False}
        for g in db.gastos_empresa.find({"activo": {"$ne": False}}, {"fecha": 1, "importe_total": 1, "categoria": 1})
    ]


@router.get("/rentabilidad")
def rentabilidad(meses: int = Query(default=12, ge=1, le=36)):
    lista_meses = meses_hasta(_mes_actual(), meses)
    pedidos = _pedidos_desde(lista_meses[0])
    gastos = list(db.gastos.find()) + _gastos_empresa()
    datos = rentabilidad_mensual(pedidos, gastos, _costos(pedidos), lista_meses)
    datos["mes_actual"] = lista_meses[-1]
    datos["nota"] = (
        "Ventas = pedidos no cancelados (precios con IVA incluido). Costo = costo de proveedor "
        "conocido (oferta más barata o precio_costo); la cobertura indica qué parte de lo vendido "
        "tiene costo cargado. Resultado = ventas − envíos − costo − gastos."
    )
    return datos


# ==========================================
# PROYECCIÓN DE VENTAS
# ==========================================

GRUPOS = {"estado", "provincia", "tipo"}


def _grupo_cliente(cliente: dict | None, agrupar: str) -> str:
    if not cliente:
        return "Sin datos"
    if agrupar == "provincia":
        return (cliente.get("provincia") or "").strip() or "Sin provincia"
    if agrupar == "tipo":
        return "Mayorista (B2B)" if str(cliente.get("tipo", "B2C")).upper() == "B2B" else "Minorista (B2C)"
    return estado_de_cliente(cliente)


def estado_de_cliente(cliente: dict) -> str:
    estado = str(cliente.get("estado_cliente") or "").upper()
    if estado:
        return estado
    return "ACTIVO" if cliente.get("activo", True) else "INACTIVO"


@router.get("/proyeccion")
def proyeccion(meses_historia: int = Query(default=6, ge=2, le=24),
               metodo: str = Query(default="tendencia", pattern="^(tendencia|promedio)$"),
               escenario_pct: float = Query(default=0, ge=-90, le=500),
               agrupar: str = Query(default="estado")):
    if agrupar not in GRUPOS:
        raise HTTPException(status_code=400, detail="agrupar debe ser estado, provincia o tipo")
    ultimo_completo = sumar_meses(_mes_actual(), -1)
    historia = meses_hasta(ultimo_completo, meses_historia)
    pedidos = [p for p in _pedidos_desde(historia[0]) if pedido_cuenta_como_venta(p)]

    ventas_mes = defaultdict(float)
    ventas_grupo = defaultdict(float)
    clientes = {
        c.get("email"): c for c in db.clientes.find(
            {"email": {"$in": list({p.get("cliente_email") for p in pedidos})}},
            {"email": 1, "estado_cliente": 1, "activo": 1, "provincia": 1, "tipo": 1},
        )
    }
    for pedido in pedidos:
        mes = mes_de(pedido.get("fecha"))
        if mes not in historia:
            continue
        total = float(pedido.get("total") or 0)
        ventas_mes[mes] += total
        ventas_grupo[_grupo_cliente(clientes.get(pedido.get("cliente_email")), agrupar)] += total

    serie = [round(ventas_mes[m], 2) for m in historia]
    futuros = [sumar_meses(ultimo_completo, i) for i in (1, 2, 3)]
    valores = proyectar(serie, 3, metodo, escenario_pct)
    total_historia = sum(ventas_grupo.values())
    gastos = list(db.gastos.find({"recurrente": True})) + [
        # admin-hoy: los gastos fijos mensuales de la sección Gastos también se proyectan.
        {"fecha": g.get("fecha"), "monto": g.get("importe_total"), "categoria": g.get("categoria"), "recurrente": True}
        for g in db.gastos_empresa.find({"fijo_mensual": True, "activo": {"$ne": False}})
    ]
    por_grupo = []
    for grupo, total in sorted(ventas_grupo.items(), key=lambda x: -x[1]):
        participacion = total / total_historia if total_historia else 0
        por_grupo.append({
            "grupo": grupo,
            "ventas_historia": round(total, 2),
            "participacion_pct": round(participacion * 100, 1),
            "proyeccion": [round(v * participacion, 2) for v in valores],
        })
    return {
        "metodo": metodo,
        "escenario_pct": escenario_pct,
        "agrupar": agrupar,
        "historia": [{"mes": m, "ventas": v} for m, v in zip(historia, serie)],
        "proyeccion": [
            {"mes": m, "ventas": v, "gastos_recurrentes": round(sum(gasto_en_mes(g, m) for g in gastos), 2)}
            for m, v in zip(futuros, valores)
        ],
        "por_grupo": por_grupo,
        "nota": "Tendencia lineal (mínimos cuadrados) o promedio de los últimos 3 meses completos, "
                "ajustada por el escenario. El reparto por grupo usa la participación histórica.",
    }
