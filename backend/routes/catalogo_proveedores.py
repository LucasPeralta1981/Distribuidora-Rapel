"""Etapa 2: multi-proveedor, producto maestro, equivalentes técnicos y comparador.

Todo es nuevo y vive al lado de lo existente:
- ``ofertas_proveedor``: una fila por (producto, proveedor, SKU del proveedor).
- ``productos.maestro_codigo``: si está, el producto es el mismo artículo
  (misma marca + modelo) que el producto maestro, cargado desde otro proveedor.
- ``productos.equivalentes``: códigos de productos de OTRA marca con las mismas
  especificaciones técnicas (los vincula el administrador a mano).

Un producto sin estos campos funciona exactamente igual que antes.
"""

import re
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services import auditoria_service
from services.security_service import verificar_admin

router = APIRouter(
    prefix="/catalogo",
    tags=["Catálogo multi-proveedor"],
    dependencies=[Depends(verificar_admin)],
)

DISPONIBILIDADES = {"DISPONIBLE", "SIN_STOCK", "CONSULTAR", "DESCONOCIDO"}


class OfertaProveedorBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sku_proveedor: str = Field(default="", max_length=80)
    costo: float | None = Field(default=None, ge=0)
    precio: float | None = Field(default=None, ge=0)
    stock: int | None = Field(default=None, ge=0)
    disponibilidad: str = Field(default="DESCONOCIDO", max_length=20)
    link: str = Field(default="", max_length=500)
    nota: str = Field(default="", max_length=500)


class CrearOfertaProveedor(OfertaProveedorBase):
    producto_codigo: str = Field(min_length=1, max_length=80)
    proveedor_id: str = Field(min_length=1, max_length=40)


class EditarOfertaProveedor(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sku_proveedor: str | None = Field(default=None, max_length=80)
    costo: float | None = Field(default=None, ge=0)
    precio: float | None = Field(default=None, ge=0)
    stock: int | None = Field(default=None, ge=0)
    disponibilidad: str | None = Field(default=None, max_length=20)
    link: str | None = Field(default=None, max_length=500)
    nota: str | None = Field(default=None, max_length=500)
    activo: bool | None = None


class VincularMaestro(BaseModel):
    maestro_codigo: str = Field(min_length=1, max_length=80)


class VincularEquivalente(BaseModel):
    codigo: str = Field(min_length=1, max_length=80)


def _ahora():
    return datetime.now(timezone.utc)


def _oid(valor: str, mensaje="Identificador inválido"):
    try:
        return ObjectId(str(valor))
    except Exception as error:
        raise HTTPException(status_code=400, detail=mensaje) from error


def _producto(codigo: str) -> dict:
    producto = db.productos.find_one({"codigo": codigo})
    if not producto:
        raise HTTPException(status_code=404, detail=f"Producto {codigo} no encontrado")
    return producto


def _disponibilidad(valor: str | None) -> str:
    valor = (valor or "DESCONOCIDO").strip().upper()
    if valor not in DISPONIBILIDADES:
        raise HTTPException(status_code=400, detail="Disponibilidad inválida (DISPONIBLE, SIN_STOCK, CONSULTAR, DESCONOCIDO).")
    return valor


def _link(valor: str | None) -> str:
    valor = (valor or "").strip()
    if valor and not re.match(r"^https?://", valor, re.I):
        raise HTTPException(status_code=400, detail="El link debe empezar con http:// o https://")
    return valor


def codigo_maestro(producto: dict) -> str:
    return producto.get("maestro_codigo") or producto.get("codigo")


def codigos_del_grupo(producto: dict) -> list[str]:
    maestro = codigo_maestro(producto)
    codigos = [maestro]
    for hijo in db.productos.find({"maestro_codigo": maestro}, {"codigo": 1}):
        if hijo.get("codigo") and hijo["codigo"] not in codigos:
            codigos.append(hijo["codigo"])
    if producto.get("codigo") not in codigos:
        codigos.append(producto.get("codigo"))
    return codigos


def _serializar_oferta(oferta: dict) -> dict:
    resultado = dict(oferta)
    resultado["_id"] = str(resultado["_id"])
    for campo in ("actualizado_en", "creado_en"):
        if isinstance(resultado.get(campo), datetime):
            resultado[campo] = resultado[campo].isoformat()
    sync = resultado.get("sync")
    if isinstance(sync, dict) and isinstance(sync.get("fecha"), datetime):
        resultado["sync"] = {**sync, "fecha": sync["fecha"].isoformat()}
    return resultado


def _valor_comparable(oferta: dict):
    """Para comparar proveedores se usa el costo; si falta, el precio."""
    for campo in ("costo", "precio"):
        valor = oferta.get(campo)
        if isinstance(valor, (int, float)) and valor > 0:
            return float(valor)
    return None


def marcar_mas_barata(ofertas: list[dict]) -> list[dict]:
    valores = [v for v in (_valor_comparable(o) for o in ofertas) if v is not None]
    minimo = min(valores) if valores else None
    for oferta in ofertas:
        valor = _valor_comparable(oferta)
        oferta["valor_comparado"] = valor
        oferta["mas_barata"] = minimo is not None and valor == minimo
        oferta["diferencia_vs_mas_barata_pct"] = (
            round((valor / minimo - 1) * 100, 1) if minimo and valor else None
        )
    return ofertas


def ofertas_de_codigos(codigos: list[str], solo_activas=True) -> list[dict]:
    filtro: dict = {"producto_codigo": {"$in": codigos}}
    if solo_activas:
        filtro["activo"] = {"$ne": False}
    return [_serializar_oferta(o) for o in db.ofertas_proveedor.find(filtro)]


def _resumen_producto(producto: dict) -> dict:
    return {
        "codigo": producto.get("codigo"),
        "nombre": producto.get("nombre"),
        "marca": producto.get("marca", ""),
        "modelo": producto.get("modelo", ""),
        "categoria": producto.get("categoria", ""),
        "precio": producto.get("precio"),
        "precio_base": producto.get("precio_base"),
        "coeficiente": producto.get("coeficiente"),
        "stock": producto.get("stock"),
        "venta_habilitada": producto.get("venta_habilitada", True),
        "maestro_codigo": producto.get("maestro_codigo"),
        "activo": producto.get("activo", True),
    }


# ==========================================
# OFERTAS DE PROVEEDOR
# ==========================================

@router.get("/ofertas")
def listar_ofertas(producto: str | None = None, proveedor_id: str | None = None,
                   incluir_inactivas: bool = False):
    filtro: dict = {}
    if producto:
        filtro["producto_codigo"] = {"$in": codigos_del_grupo(_producto(producto))}
    if proveedor_id:
        filtro["proveedor_id"] = proveedor_id
    if not incluir_inactivas:
        filtro["activo"] = {"$ne": False}
    return [_serializar_oferta(o) for o in db.ofertas_proveedor.find(filtro).limit(2000)]


@router.post("/ofertas", status_code=201)
def crear_oferta(datos: CrearOfertaProveedor, usuario: dict = Depends(verificar_admin)):
    producto = _producto(datos.producto_codigo)
    proveedor = db.proveedores.find_one({"_id": _oid(datos.proveedor_id, "Proveedor inválido")})
    if not proveedor:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado")
    sku = datos.sku_proveedor.strip()
    if sku and db.ofertas_proveedor.find_one({
        "proveedor_id": datos.proveedor_id, "sku_proveedor": sku,
        "producto_codigo": producto["codigo"], "activo": {"$ne": False},
    }):
        raise HTTPException(status_code=409, detail="Ese SKU de ese proveedor ya está cargado para este producto.")

    documento = datos.model_dump()
    documento.update({
        "producto_codigo": producto["codigo"],
        "proveedor_nombre": proveedor.get("empresa", ""),
        "conector": proveedor.get("conector", ""),
        "disponibilidad": _disponibilidad(datos.disponibilidad),
        "link": _link(datos.link),
        "activo": True,
        "creado_en": _ahora(),
        "actualizado_en": _ahora(),
        "origen_actualizacion": "manual",
    })
    resultado = db.ofertas_proveedor.insert_one(documento)
    auditoria_service.registrar(db, usuario, "oferta_proveedor", "crear",
                                str(resultado.inserted_id), None, documento)
    return {"ok": True, "id": str(resultado.inserted_id)}


@router.patch("/ofertas/{oferta_id}")
def editar_oferta(oferta_id: str, datos: EditarOfertaProveedor, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(oferta_id, "Oferta inválida")
    antes = db.ofertas_proveedor.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Oferta no encontrada")
    cambios = datos.model_dump(exclude_unset=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar")
    if "disponibilidad" in cambios:
        cambios["disponibilidad"] = _disponibilidad(cambios["disponibilidad"])
    if "link" in cambios:
        cambios["link"] = _link(cambios["link"])
    cambios["actualizado_en"] = _ahora()
    cambios["origen_actualizacion"] = "manual"
    db.ofertas_proveedor.update_one({"_id": identificador}, {"$set": cambios})
    auditoria_service.registrar(db, usuario, "oferta_proveedor", "editar", oferta_id,
                                antes, {**antes, **cambios})
    return {"ok": True}


@router.delete("/ofertas/{oferta_id}")
def desactivar_oferta(oferta_id: str, usuario: dict = Depends(verificar_admin)):
    identificador = _oid(oferta_id, "Oferta inválida")
    antes = db.ofertas_proveedor.find_one({"_id": identificador})
    if not antes:
        raise HTTPException(status_code=404, detail="Oferta no encontrada")
    db.ofertas_proveedor.update_one(
        {"_id": identificador}, {"$set": {"activo": False, "actualizado_en": _ahora()}}
    )
    auditoria_service.registrar(db, usuario, "oferta_proveedor", "desactivar", oferta_id,
                                antes, {**antes, "activo": False})
    return {"ok": True, "activo": False}


# ==========================================
# PRODUCTO MAESTRO (mismo artículo, distinto proveedor)
# ==========================================

def _normalizar(texto) -> str:
    return re.sub(r"[^a-z0-9]", "", str(texto or "").lower())


@router.get("/sugerencias-maestro")
def sugerencias_maestro(limite: int = Query(default=100, ge=1, le=500)):
    """Grupos de productos con la misma marca + modelo que todavía no están unidos."""
    grupos: dict[str, list[dict]] = {}
    for producto in db.productos.find(
        {"activo": {"$ne": False}, "modelo": {"$nin": [None, ""]}},
        {"codigo": 1, "nombre": 1, "marca": 1, "modelo": 1, "maestro_codigo": 1, "proveedor": 1, "precio": 1},
    ):
        clave = f"{_normalizar(producto.get('marca'))}|{_normalizar(producto.get('modelo'))}"
        if clave.startswith("|") or clave.endswith("|"):
            continue
        grupos.setdefault(clave, []).append(producto)

    sugerencias = []
    for productos in grupos.values():
        if len(productos) < 2:
            continue
        maestros = {codigo_maestro(p) for p in productos}
        if len(maestros) == 1:
            continue  # ya están todos unidos
        sugerencias.append({
            "marca": productos[0].get("marca"),
            "modelo": productos[0].get("modelo"),
            "productos": [{**_resumen_producto(p), "proveedor": p.get("proveedor", "")} for p in productos],
        })
        if len(sugerencias) >= limite:
            break
    return sugerencias


@router.post("/productos/{codigo}/maestro")
def vincular_maestro(codigo: str, datos: VincularMaestro, usuario: dict = Depends(verificar_admin)):
    producto = _producto(codigo)
    maestro = _producto(datos.maestro_codigo)
    maestro_final = codigo_maestro(maestro)
    if maestro_final == codigo:
        raise HTTPException(status_code=400, detail="Un producto no puede ser maestro de sí mismo.")
    if db.productos.find_one({"maestro_codigo": codigo}):
        raise HTTPException(
            status_code=409,
            detail="Este producto ya es maestro de otros. Desvinculá esos primero o elegilo como maestro.",
        )
    db.productos.update_one({"codigo": codigo}, {"$set": {"maestro_codigo": maestro_final}})
    auditoria_service.registrar(db, usuario, "producto", "vincular_maestro", codigo,
                                {"maestro_codigo": producto.get("maestro_codigo")},
                                {"maestro_codigo": maestro_final})
    return {"ok": True, "maestro_codigo": maestro_final}


@router.delete("/productos/{codigo}/maestro")
def desvincular_maestro(codigo: str, usuario: dict = Depends(verificar_admin)):
    producto = _producto(codigo)
    if not producto.get("maestro_codigo"):
        return {"ok": True, "maestro_codigo": None}
    db.productos.update_one({"codigo": codigo}, {"$unset": {"maestro_codigo": ""}})
    auditoria_service.registrar(db, usuario, "producto", "desvincular_maestro", codigo,
                                {"maestro_codigo": producto.get("maestro_codigo")},
                                {"maestro_codigo": None})
    return {"ok": True, "maestro_codigo": None}


# ==========================================
# EQUIVALENTES TÉCNICOS (otra marca, mismas especificaciones)
# ==========================================

@router.post("/productos/{codigo}/equivalentes")
def vincular_equivalente(codigo: str, datos: VincularEquivalente, usuario: dict = Depends(verificar_admin)):
    if datos.codigo == codigo:
        raise HTTPException(status_code=400, detail="Elegí otro producto.")
    _producto(codigo)
    _producto(datos.codigo)
    db.productos.update_one({"codigo": codigo}, {"$addToSet": {"equivalentes": datos.codigo}})
    db.productos.update_one({"codigo": datos.codigo}, {"$addToSet": {"equivalentes": codigo}})
    auditoria_service.registrar(db, usuario, "producto", "vincular_equivalente", codigo,
                                None, {"equivalente": datos.codigo})
    return {"ok": True}


@router.delete("/productos/{codigo}/equivalentes/{otro}")
def desvincular_equivalente(codigo: str, otro: str, usuario: dict = Depends(verificar_admin)):
    db.productos.update_one({"codigo": codigo}, {"$pull": {"equivalentes": otro}})
    db.productos.update_one({"codigo": otro}, {"$pull": {"equivalentes": codigo}})
    auditoria_service.registrar(db, usuario, "producto", "desvincular_equivalente", codigo,
                                {"equivalente": otro}, None)
    return {"ok": True}


# ==========================================
# COMPARADOR
# ==========================================

def _mejor_oferta(ofertas: list[dict]):
    candidatas = [o for o in ofertas if _valor_comparable(o) is not None]
    return min(candidatas, key=_valor_comparable) if candidatas else None


@router.get("/productos/{codigo}/comparador")
def comparador(codigo: str):
    producto = _producto(codigo)
    grupo_codigos = codigos_del_grupo(producto)
    grupo = [_resumen_producto(p) for p in db.productos.find({"codigo": {"$in": grupo_codigos}})]
    ofertas = marcar_mas_barata(ofertas_de_codigos(grupo_codigos))

    equivalentes_codigos = set()
    for p in db.productos.find({"codigo": {"$in": grupo_codigos}}, {"equivalentes": 1}):
        equivalentes_codigos.update(p.get("equivalentes") or [])
    equivalentes_codigos -= set(grupo_codigos)

    opciones = []
    mejor_propia = _mejor_oferta(ofertas)
    opciones.append({
        "codigo": codigo_maestro(producto), "es_este_producto": True,
        "valor": _valor_comparable(mejor_propia) if mejor_propia else None,
    })
    equivalentes = []
    for equivalente in db.productos.find({"codigo": {"$in": sorted(equivalentes_codigos)}}):
        ofertas_eq = ofertas_de_codigos(codigos_del_grupo(equivalente))
        mejor = _mejor_oferta(ofertas_eq)
        fila = {
            **_resumen_producto(equivalente),
            "mejor_oferta": mejor,
            "cantidad_ofertas": len(ofertas_eq),
        }
        equivalentes.append(fila)
        opciones.append({"codigo": equivalente.get("codigo"), "es_este_producto": False,
                         "valor": _valor_comparable(mejor) if mejor else None})

    valores = [o["valor"] for o in opciones if o["valor"] is not None]
    minimo = min(valores) if valores else None
    for fila in equivalentes:
        valor = _valor_comparable(fila["mejor_oferta"]) if fila["mejor_oferta"] else None
        fila["mas_barato"] = minimo is not None and valor == minimo
    valores_ofertas = [o["valor_comparado"] for o in ofertas if o.get("valor_comparado")]
    return {
        "producto": _resumen_producto(producto),
        "maestro_codigo": codigo_maestro(producto),
        "grupo": grupo,
        "ofertas": sorted(ofertas, key=lambda o: (o.get("valor_comparado") is None, o.get("valor_comparado") or 0)),
        "equivalentes": equivalentes,
        "resumen": {
            "cantidad_ofertas": len(ofertas),
            "costo_minimo": min(valores_ofertas) if valores_ofertas else None,
            "costo_maximo": max(valores_ofertas) if valores_ofertas else None,
            "ahorro_posible": (max(valores_ofertas) - min(valores_ofertas)) if len(valores_ofertas) > 1 else 0,
            "mas_barato_es_equivalente": any(f.get("mas_barato") for f in equivalentes)
            and not (mejor_propia and _valor_comparable(mejor_propia) == minimo),
        },
    }


def costo_conocido(producto: dict, ofertas_por_codigo: dict | None = None):
    """Mejor costo conocido para rentabilidad: oferta más barata con costo > producto.precio_costo."""
    ofertas = (ofertas_por_codigo or {}).get(producto.get("codigo"))
    if ofertas is None:
        ofertas = [o for o in db.ofertas_proveedor.find(
            {"producto_codigo": {"$in": codigos_del_grupo(producto)}, "activo": {"$ne": False}}
        )]
    costos = [float(o["costo"]) for o in ofertas if isinstance(o.get("costo"), (int, float)) and o["costo"] > 0]
    if costos:
        return min(costos)
    valor = producto.get("precio_costo")
    if isinstance(valor, (int, float)) and valor > 0:
        return float(valor)
    return None
