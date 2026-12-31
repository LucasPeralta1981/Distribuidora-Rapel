from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database.mongodb import db
from services import entrega_service
from services.security_service import verificar_admin


router = APIRouter(
    prefix="/compras",
    tags=["Compras a proveedor"],
    dependencies=[Depends(verificar_admin)],
)


class ItemCompra(BaseModel):
    codigo: str = Field(min_length=1)
    cantidad: int = Field(gt=0)
    costo_unitario: float | None = Field(default=None, ge=0)


class CrearCompra(BaseModel):
    proveedor: str = ""
    comprobante: str = ""
    nota: str = ""
    items: list[ItemCompra] = Field(min_length=1, max_length=500)


@router.get("/")
def listar_compras():
    resultado = []
    for compra in db.compras_proveedor.find().sort("fecha", -1).limit(100):
        compra["_id"] = str(compra["_id"])
        resultado.append(compra)
    return resultado


@router.post("/", status_code=201)
def registrar_compra(compra: CrearCompra):
    """Carga una compra al proveedor y suma las unidades al stock."""
    codigos = [item.codigo.strip() for item in compra.items]
    existentes = {
        producto["codigo"]: producto
        for producto in db.productos.find(
            {"codigo": {"$in": codigos}},
            {"codigo": 1, "nombre": 1, "stock": 1},
        )
    }
    faltantes = [codigo for codigo in codigos if codigo not in existentes]
    if faltantes:
        raise HTTPException(
            status_code=404,
            detail="Estos códigos no existen en el catálogo: " + ", ".join(faltantes[:20]),
        )

    items = []
    total = 0.0
    for item in compra.items:
        codigo = item.codigo.strip()
        db.productos.update_one({"codigo": codigo}, {"$inc": {"stock": item.cantidad}})
        if item.costo_unitario is not None:
            total += item.costo_unitario * item.cantidad
        items.append({
            "codigo": codigo,
            "nombre": existentes[codigo].get("nombre", ""),
            "cantidad": item.cantidad,
            "costo_unitario": item.costo_unitario,
        })

    documento = {
        "proveedor": compra.proveedor.strip(),
        "comprobante": compra.comprobante.strip(),
        "nota": compra.nota.strip(),
        "items": items,
        "total": round(total, 2),
        "fecha": datetime.now(timezone.utc),
    }
    resultado = db.compras_proveedor.insert_one(documento)
    documento["_id"] = str(resultado.inserted_id)
    return documento


# ==========================================
# ÓRDENES DE COMPRA DESDE UN PEDIDO DE CLIENTE ("Pedir a proveedor")
# ==========================================
# Se guardan en la misma colección ``compras_proveedor`` con ``tipo: "ORDEN"``
# y ``estado: "PEDIDA"``. A diferencia de la compra de arriba, NO suman stock
# al crearse: el stock se suma recién cuando se marca como recibida.
# Las compras viejas (sin ``tipo``) siguen funcionando igual.

ESTADO_ORDEN_PEDIDA = "PEDIDA"
ESTADO_ORDEN_RECIBIDA = "RECIBIDA"
ESTADO_ORDEN_ANULADA = "ANULADA"


class ItemOrdenCompra(BaseModel):
    codigo: str = Field(min_length=1, max_length=80)
    nombre: str = Field(default="", max_length=300)
    sku_proveedor: str = Field(default="", max_length=80)
    cantidad: int = Field(gt=0, le=100000)
    costo_unitario: float | None = Field(default=None, ge=0)
    nota: str = Field(default="", max_length=300)
    oferta_id: str = Field(default="", max_length=40)


class CrearOrdenCompra(BaseModel):
    pedido_id: str = Field(default="", max_length=40)
    proveedor_id: str = Field(default="", max_length=40)
    proveedor: str = Field(default="", max_length=160)
    telefono: str = Field(default="", max_length=40)
    nota: str = Field(default="", max_length=1000)
    items: list[ItemOrdenCompra] = Field(min_length=1, max_length=500)


class CrearOrdenesCompra(BaseModel):
    ordenes: list[CrearOrdenCompra] = Field(min_length=1, max_length=30)


def _oid_o_none(valor):
    try:
        return ObjectId(str(valor))
    except Exception:
        return None


def _iso(valor):
    return valor.isoformat() if isinstance(valor, datetime) else valor


def _serializar_compra(compra: dict) -> dict:
    resultado = dict(compra)
    resultado["_id"] = str(resultado["_id"])
    for campo in ("fecha", "recibida_en", "anulada_en"):
        if campo in resultado:
            resultado[campo] = _iso(resultado[campo])
    return resultado


def _buscar_pedido(pedido_id: str) -> dict:
    identificador = _oid_o_none(pedido_id)
    pedido = db.pedidos.find_one({"_id": identificador}) if identificador else None
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    return pedido


def _numero(valor, por_defecto=None):
    return float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) else por_defecto


def en_camino_por_codigo(codigos: list[str]) -> dict:
    """Unidades ya pedidas al proveedor (órdenes PEDIDA) que todavía no llegaron."""
    resultado: dict = {}
    for orden in db.compras_proveedor.find({"tipo": "ORDEN", "estado": ESTADO_ORDEN_PEDIDA}):
        for item in orden.get("items") or []:
            if item.get("codigo") in codigos:
                resultado[item["codigo"]] = resultado.get(item["codigo"], 0) + int(item.get("cantidad") or 0)
    return resultado


def faltante_sugerido(cantidad: int, producto: dict | None, en_camino: int = 0) -> int:
    """Cuántas unidades de este renglón hay que pedirle al proveedor.

    El stock se descuenta al crear el pedido (los productos "a pedido" pueden
    quedar en negativo), así que lo que falta es el stock negativo, como
    máximo la cantidad del renglón y descontando lo que ya está en camino.
    """
    cantidad = int(cantidad or 0)
    if cantidad <= 0:
        return 0
    if not producto:
        return cantidad
    stock = _numero(producto.get("stock"))
    if stock is None:
        return cantidad if producto.get("a_pedido") else 0
    falta = max(0, -int(stock) - int(en_camino or 0))
    return min(cantidad, falta)


def _disponible(oferta: dict) -> bool:
    if str(oferta.get("disponibilidad") or "").upper() == "SIN_STOCK":
        return False
    stock = oferta.get("stock")
    return not (isinstance(stock, (int, float)) and stock <= 0)


def elegir_oferta(ofertas: list[dict]):
    """La más barata con stock en el proveedor; si ninguna tiene, la más barata."""
    def costo(oferta):
        valor = _numero(oferta.get("costo")) or _numero(oferta.get("precio"))
        return valor if valor and valor > 0 else None

    for grupo in ([o for o in ofertas if _disponible(o)], ofertas):
        con_costo = [o for o in grupo if costo(o) is not None]
        if con_costo:
            return min(con_costo, key=costo)
    return ofertas[0] if ofertas else None


def _proveedores_por_id() -> dict:
    return {str(p["_id"]): p for p in db.proveedores.find()}


def _datos_proveedor(proveedor: dict | None) -> dict:
    proveedor = proveedor or {}
    return {
        "proveedor_id": str(proveedor["_id"]) if proveedor.get("_id") else "",
        "proveedor_nombre": proveedor.get("empresa", ""),
        "proveedor_telefono": proveedor.get("telefono", ""),
        "proveedor_contacto": proveedor.get("contacto", ""),
        "proveedor_email": proveedor.get("email", ""),
    }


@router.get("/pedido/{pedido_id}/sugerencia")
def sugerencia_orden_desde_pedido(pedido_id: str):
    """Arma la orden de compra sugerida para un pedido de cliente.

    Por cada renglón del pedido devuelve el producto, el stock, lo que ya está
    en camino, cuánto conviene pedir y las ofertas de proveedor (SKU, costo)
    con la más barata disponible preseleccionada.
    """
    from routes.catalogo_proveedores import codigos_del_grupo, ofertas_de_codigos

    pedido = _buscar_pedido(pedido_id)
    items_pedido = pedido.get("items") or []
    codigos = [str(i.get("codigo") or "") for i in items_pedido if i.get("codigo")]
    productos = {p["codigo"]: p for p in db.productos.find({"codigo": {"$in": codigos}})}
    en_camino = en_camino_por_codigo(codigos)
    proveedores = _proveedores_por_id()
    por_nombre = {str(p.get("empresa", "")).strip().lower(): p for p in proveedores.values()}
    config_logistica = entrega_service.obtener_config(db)

    def logistica_de(nombre):
        """Flete por bulto (interno) y hora de corte del proveedor, para el panel."""
        entrada = entrega_service.buscar_proveedor(config_logistica, nombre)
        if not entrada:
            return {"flete_bulto": None, "hora_corte": "", "plazo": ""}
        return {
            "flete_bulto": entrada.get("flete_bulto"),
            "hora_corte": entrada.get("hora_corte", ""),
            "plazo": entrada.get("plazo", ""),
        }

    renglones = []
    for item in items_pedido:
        codigo = str(item.get("codigo") or "")
        producto = productos.get(codigo)
        ofertas = []
        if producto:
            for oferta in ofertas_de_codigos(codigos_del_grupo(producto)):
                proveedor = proveedores.get(str(oferta.get("proveedor_id") or ""))
                datos = _datos_proveedor(proveedor)
                datos["proveedor_id"] = str(oferta.get("proveedor_id") or "")
                datos["proveedor_nombre"] = datos["proveedor_nombre"] or oferta.get("proveedor_nombre", "")
                ofertas.append({
                    "oferta_id": oferta["_id"],
                    "producto_codigo": oferta.get("producto_codigo"),
                    "sku_proveedor": oferta.get("sku_proveedor", ""),
                    "costo": _numero(oferta.get("costo")),
                    "precio": _numero(oferta.get("precio")),
                    "stock": oferta.get("stock"),
                    "disponibilidad": oferta.get("disponibilidad", "DESCONOCIDO"),
                    "link": oferta.get("link", ""),
                    **datos,
                    **logistica_de(datos["proveedor_nombre"]),
                })
            if not ofertas and producto.get("proveedor"):
                # Sin ofertas cargadas: usa el proveedor y el costo de la ficha del producto.
                proveedor = por_nombre.get(str(producto["proveedor"]).strip().lower())
                datos = _datos_proveedor(proveedor)
                datos["proveedor_nombre"] = datos["proveedor_nombre"] or producto["proveedor"]
                ofertas.append({
                    "oferta_id": "",
                    "producto_codigo": codigo,
                    "sku_proveedor": producto.get("sku_proveedor") or producto.get("codigo_proveedor") or "",
                    "costo": _numero(producto.get("precio_costo")),
                    "precio": None,
                    "stock": None,
                    "disponibilidad": "DESCONOCIDO",
                    "link": "",
                    "desde_ficha": True,
                    **datos,
                    **logistica_de(datos["proveedor_nombre"]),
                })
        elegida = elegir_oferta(ofertas)
        cantidad = int(item.get("cantidad") or 0)
        sugerido = faltante_sugerido(cantidad, producto, en_camino.get(codigo, 0))
        renglones.append({
            "codigo": codigo,
            "sku": item.get("sku") or codigo,
            "nombre": item.get("nombre") or (producto or {}).get("nombre", ""),
            "cantidad_pedido": cantidad,
            "stock": (producto or {}).get("stock"),
            "a_pedido": bool((producto or {}).get("a_pedido")),
            "en_camino": en_camino.get(codigo, 0),
            "cantidad_sugerida": sugerido,
            "necesita_pedir": sugerido > 0,
            "ofertas": ofertas,
            "oferta_elegida": elegida.get("oferta_id") if elegida else None,
            "proveedor_elegido": elegida.get("proveedor_id") if elegida else None,
            "existe_producto": producto is not None,
        })

    ordenes = [
        _serializar_compra(o)
        for o in db.compras_proveedor.find({"tipo": "ORDEN", "pedido_id": str(pedido["_id"])}).sort("fecha", -1)
    ]
    return {
        "pedido": {
            "_id": str(pedido["_id"]),
            "estado": pedido.get("estado"),
            "estado_pago": pedido.get("estado_pago"),
            "cliente_email": pedido.get("cliente_email", ""),
            "nombre": pedido.get("nombre_facturacion", ""),
            "total": pedido.get("total"),
        },
        "renglones": renglones,
        "ordenes": ordenes,
    }


def _siguiente_numero_orden() -> str:
    cantidad = db.compras_proveedor.count_documents({"tipo": "ORDEN"})
    numero = cantidad + 1
    while db.compras_proveedor.find_one({"tipo": "ORDEN", "numero": f"OC-{numero:05d}"}):
        numero += 1
    return f"OC-{numero:05d}"


@router.get("/ordenes")
def listar_ordenes(pedido_id: str | None = None, estado: str | None = None):
    filtro: dict = {"tipo": "ORDEN"}
    if pedido_id:
        filtro["pedido_id"] = pedido_id
    if estado:
        filtro["estado"] = estado.strip().upper()
    return [_serializar_compra(o) for o in db.compras_proveedor.find(filtro).sort("fecha", -1).limit(200)]


@router.post("/ordenes", status_code=201)
def crear_ordenes(datos: CrearOrdenesCompra):
    """Guarda una o más órdenes de compra (una por proveedor). No toca el stock."""
    pedido = None
    pedido_ids = {o.pedido_id.strip() for o in datos.ordenes if o.pedido_id.strip()}
    if len(pedido_ids) > 1:
        raise HTTPException(status_code=400, detail="Todas las órdenes deben ser del mismo pedido.")
    if pedido_ids:
        pedido = _buscar_pedido(next(iter(pedido_ids)))

    proveedores = _proveedores_por_id()
    creadas = []
    for orden in datos.ordenes:
        proveedor = proveedores.get(orden.proveedor_id.strip()) if orden.proveedor_id.strip() else None
        if orden.proveedor_id.strip() and not proveedor:
            raise HTTPException(status_code=404, detail="Proveedor no encontrado")
        nombre_proveedor = orden.proveedor.strip() or (proveedor or {}).get("empresa", "")
        items = []
        total = 0.0
        for item in orden.items:
            subtotal = round(item.costo_unitario * item.cantidad, 2) if item.costo_unitario is not None else None
            total += subtotal or 0
            items.append({
                "codigo": item.codigo.strip(),
                "nombre": item.nombre.strip(),
                "sku_proveedor": item.sku_proveedor.strip(),
                "cantidad": item.cantidad,
                "costo_unitario": item.costo_unitario,
                "subtotal": subtotal,
                "nota": item.nota.strip(),
                "oferta_id": item.oferta_id.strip(),
            })
        documento = {
            "tipo": "ORDEN",
            "estado": ESTADO_ORDEN_PEDIDA,
            "numero": _siguiente_numero_orden(),
            "pedido_id": str(pedido["_id"]) if pedido else "",
            "proveedor_id": orden.proveedor_id.strip(),
            "proveedor": nombre_proveedor,
            "telefono": orden.telefono.strip() or (proveedor or {}).get("telefono", ""),
            "comprobante": "",
            "nota": orden.nota.strip(),
            "items": items,
            "total": round(total, 2),
            "fecha": datetime.now(timezone.utc),
        }
        resultado = db.compras_proveedor.insert_one(documento)
        documento["_id"] = resultado.inserted_id
        creadas.append(documento)
        if pedido:
            db.pedidos.update_one(
                {"_id": pedido["_id"]},
                {
                    "$push": {"ordenes_compra": {
                        "id": str(resultado.inserted_id),
                        "numero": documento["numero"],
                        "proveedor": nombre_proveedor,
                        "fecha": documento["fecha"],
                    }},
                    "$set": {"pedido_a_proveedor": True},
                },
            )
    return {"ok": True, "ordenes": [_serializar_compra(o) for o in creadas]}


def _buscar_orden(orden_id: str) -> dict:
    identificador = _oid_o_none(orden_id)
    orden = db.compras_proveedor.find_one({"_id": identificador, "tipo": "ORDEN"}) if identificador else None
    if not orden:
        raise HTTPException(status_code=404, detail="Orden de compra no encontrada")
    return orden


@router.get("/ordenes/{orden_id}")
def obtener_orden(orden_id: str):
    return _serializar_compra(_buscar_orden(orden_id))


@router.post("/ordenes/{orden_id}/recibir")
def recibir_orden(orden_id: str):
    """Marca la orden como recibida y recién ahí suma las unidades al stock."""
    orden = _buscar_orden(orden_id)
    if orden.get("estado") != ESTADO_ORDEN_PEDIDA:
        raise HTTPException(status_code=409, detail="La orden ya fue recibida o anulada.")
    marcada = db.compras_proveedor.update_one(
        {"_id": orden["_id"], "estado": ESTADO_ORDEN_PEDIDA},
        {"$set": {"estado": ESTADO_ORDEN_RECIBIDA, "recibida_en": datetime.now(timezone.utc)}},
    )
    if marcada.modified_count == 0:
        raise HTTPException(status_code=409, detail="La orden ya fue recibida o anulada.")
    no_encontrados = []
    for item in orden.get("items") or []:
        resultado = db.productos.update_one({"codigo": item["codigo"]}, {"$inc": {"stock": int(item["cantidad"])}})
        if resultado.matched_count == 0:
            no_encontrados.append(item["codigo"])
    return {"ok": True, "estado": ESTADO_ORDEN_RECIBIDA, "no_encontrados": no_encontrados}


@router.post("/ordenes/{orden_id}/anular")
def anular_orden(orden_id: str):
    orden = _buscar_orden(orden_id)
    if orden.get("estado") != ESTADO_ORDEN_PEDIDA:
        raise HTTPException(status_code=409, detail="Solo se puede anular una orden que no se recibió.")
    db.compras_proveedor.update_one(
        {"_id": orden["_id"]},
        {"$set": {"estado": ESTADO_ORDEN_ANULADA, "anulada_en": datetime.now(timezone.utc)}},
    )
    if orden.get("pedido_id"):
        pedido_oid = _oid_o_none(orden["pedido_id"])
        pedido = db.pedidos.find_one({"_id": pedido_oid}) if pedido_oid else None
        if pedido:
            restantes = [o for o in pedido.get("ordenes_compra") or [] if o.get("id") != str(orden["_id"])]
            db.pedidos.update_one(
                {"_id": pedido_oid},
                {"$set": {"ordenes_compra": restantes, "pedido_a_proveedor": bool(restantes)}},
            )
    return {"ok": True, "estado": ESTADO_ORDEN_ANULADA}
