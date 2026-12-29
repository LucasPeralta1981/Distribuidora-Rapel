from fastapi import APIRouter, Depends
from fastapi import HTTPException

from database.mongodb import db

from models.crear_pedido import CrearPedido

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from bson import ObjectId

from services.stock_service import (
    descontar_stock,
    aumentar_stock
)

from services.cupon_service import (
    validar_cupon,
    calcular_descuento,
    registrar_uso_cupon
)
from services.security_service import (
    obtener_usuario_actual,
    verificar_admin,
    verificar_propietario_o_admin
)
from services.pedido_service import devolver_stock_pedido
from services.precio_service import precio_para_usuario, desglosar_iva_incluido
from services.descuento_service import calcular_linea, descuentos_vigentes
from services import combo_service, medios_pago_service, seguridad_service
from services.seguridad_service import CHECKOUT_POR_USUARIO

MEDIOS_LEGADOS = {"EFECTIVO": "EFECTIVO", "MERCADOPAGO": "MERCADOPAGO", "MERCADO_PAGO": "MERCADOPAGO",
                  "TRANSFERENCIA": "TRANSFERENCIA", "CUENTA_CORRIENTE": "CUENTA_CORRIENTE"}

# Campos internos de seguridad que el cliente no ve en sus pedidos (Etapa 4).
CAMPOS_INTERNOS = ("riesgo", "revision", "sello", "ajuste_por", "pago_registrado_por",
                   "cuenta_corriente_cargada", "cuenta_corriente_liberada",
                   # Notas y marcas internas del admin (QA 29/12: el cliente veía
                   # el motivo del pago manual y el detalle del aviso por mail).
                   "nota_pago", "medio_pago_elegido", "aviso_venta_enviado",
                   "aviso_venta_fecha", "aviso_venta_detalle", "stock_devuelto",
                   "devolucion")


def vista_cliente(pedido: dict, usuario: dict) -> dict:
    if usuario.get("rol") == "ADMIN":
        return pedido
    for campo in CAMPOS_INTERNOS:
        pedido.pop(campo, None)
    if isinstance(pedido.get("comprobante"), dict):
        pedido["comprobante"] = {k: v for k, v in pedido["comprobante"].items() if k != "archivo_id"}
    return pedido


# Estados que el administrador puede poner a mano. El pago nunca se marca por acá.
ESTADOS_MANUALES = {"PENDIENTE", "PREPARANDO", "DESPACHADO", "ENTREGADO"}

router = APIRouter(
    prefix="/pedidos",
    tags=["Pedidos"]
)


# ==========================================
# LISTAR PEDIDOS
# ==========================================

@router.get("/", dependencies=[Depends(verificar_admin)])
def listar_pedidos():

    pedidos = []

    for pedido in db.pedidos.find():

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            pedido
        )

    return pedidos


# ==========================================
# PEDIDOS POR CLIENTE
# ==========================================

@router.get("/cliente/{email}")
def pedidos_por_cliente(
    email: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    verificar_propietario_o_admin(email, usuario)

    pedidos = []

    for pedido in db.pedidos.find(
        {
            "cliente_email": email
        }
    ):

        pedido["_id"] = str(
            pedido["_id"]
        )

        pedidos.append(
            vista_cliente(pedido, usuario)
        )

    return pedidos


# ==========================================
# OBTENER PEDIDO
# ==========================================

@router.get("/{pedido_id}")
def obtener_pedido(
    pedido_id: str,
    usuario: dict = Depends(obtener_usuario_actual)
):

    try:

        pedido = db.pedidos.find_one(
            {
                "_id": ObjectId(
                    pedido_id
                )
            }
        )

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="ID de pedido inválido"
        )

    if not pedido:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    verificar_propietario_o_admin(
        pedido.get("cliente_email", ""),
        usuario
    )

    pedido = vista_cliente(pedido, usuario)

    pedido["_id"] = str(
        pedido["_id"]
    )

    return pedido

# ==========================================
# CREAR PEDIDO DESDE CARRITO
# ==========================================

@router.post("/crear-desde-carrito")
def crear_desde_carrito(
    data: CrearPedido,
    usuario: dict = Depends(obtener_usuario_actual)
):

    cliente_email = usuario["email"]

    # Etapa 4: límite de intentos de checkout por cuenta (generoso).
    if CHECKOUT_POR_USUARIO.sumar(str(cliente_email).lower()):
        raise HTTPException(
            status_code=429,
            detail="Hiciste muchos pedidos seguidos. Esperá unos minutos y volvé a intentar."
        )

    medio_pago = MEDIOS_LEGADOS.get(str(data.medio_pago or "").strip().upper())
    if not medio_pago:
        raise HTTPException(status_code=400, detail="Medio de pago inválido")
    cliente_doc = db.clientes.find_one({"email": cliente_email})
    if not isinstance(cliente_doc, dict):
        cliente_doc = None
    medios_ok = {m["codigo"] for m in medios_pago_service.medios_disponibles(db, cliente_doc)}
    if medio_pago not in medios_ok:
        raise HTTPException(
            status_code=409,
            detail="Ese medio de pago no está disponible. Elegí otro para continuar."
        )

    carrito = db.carritos.find_one(
        {
            "cliente_email": cliente_email
        }
    )

    if not carrito:

        raise HTTPException(
            status_code=404,
            detail="Carrito no encontrado"
        )

    if len(
        carrito["items"]
    ) == 0:

        raise HTTPException(
            status_code=400,
            detail="Carrito vacío"
        )

    centavos = Decimal("0.01")
    items_pedido = []
    subtotal_decimal = Decimal("0.00")
    # Descuentos especiales (cliente / marca / rubro). Sin colección = sin descuento.
    descuentos = descuentos_vigentes(db, cliente_email)
    descuento_especial_decimal = Decimal("0.00")
    detalle_descuentos = []
    combos_pedido = []

    # Tomar precio y descripción del catálogo vigente, nunca del carrito.
    for item_carrito in carrito["items"]:
        cantidad = item_carrito.get("cantidad", 0)
        if not isinstance(cantidad, int) or cantidad <= 0:
            raise HTTPException(
                status_code=400,
                detail="El carrito contiene una cantidad inválida"
            )

        if combo_service.es_combo(item_carrito):
            # Opción de compra de una oferta: precio fijo de la oferta guardada.
            # Sus productos pueden ser "sólo consulta" (los eligió el admin).
            # No se le suman descuentos especiales: ya es precio final.
            try:
                resuelto = combo_service.resolver_codigo(db, item_carrito.get("codigo"))
            except combo_service.ComboNoDisponible as error:
                raise HTTPException(status_code=409, detail=error.mensaje)
            if cantidad > combo_service.MAXIMO_CANTIDAD_COMBO:
                raise HTTPException(status_code=400, detail="El carrito contiene una cantidad inválida")
            renglones, resumen = combo_service.renglones_pedido(resuelto, cantidad, len(combos_pedido))
            items_pedido.extend(renglones)
            combos_pedido.append(resumen)
            subtotal_decimal += Decimal(str(resumen["subtotal"])).quantize(centavos)
            continue

        producto = db.productos.find_one({
            "codigo": item_carrito.get("codigo"),
            "activo": {"$ne": False}
        })
        if not producto:
            raise HTTPException(
                status_code=409,
                detail="Un producto del carrito ya no está disponible"
            )
        # Aceites y neumáticos (y todo lo "solo consulta") nunca se venden online.
        if producto.get("venta_habilitada") is False or producto.get("solo_consulta") is True:
            raise HTTPException(
                status_code=409,
                detail="El carrito tiene un producto que es sólo de consulta. Quitalo para continuar."
            )

        precio = Decimal(str(precio_para_usuario(producto, usuario))).quantize(centavos)
        if precio < 0:
            raise HTTPException(
                status_code=409,
                detail="Un producto tiene un precio inválido"
            )

        subtotal_item = (precio * cantidad).quantize(centavos)
        subtotal_decimal += subtotal_item
        items_pedido.append({
            "codigo": producto["codigo"],
            "sku": producto.get("sku", producto["codigo"]),
            "nombre": producto["nombre"],
            "precio": float(precio),
            "precio_unitario": float(precio),
            "cantidad": cantidad,
            "subtotal": float(subtotal_item)
        })
        if descuentos:
            linea = calcular_linea(descuentos, producto, subtotal_item)
            if linea["monto"] > 0:
                items_pedido[-1]["descuento_especial_pct"] = linea["porcentaje"]
                items_pedido[-1]["descuento_especial"] = float(linea["monto"])
                items_pedido[-1]["descuento_especial_detalle"] = linea["detalle"]
                descuento_especial_decimal += linea["monto"]
                for texto in linea["detalle"]:
                    if texto not in detalle_descuentos:
                        detalle_descuentos.append(texto)

    codigo_cupon = data.cupon or carrito.get("cupon")
    descuento_decimal = Decimal("0.00")
    if codigo_cupon:
        cupon = validar_cupon(codigo_cupon)
        if not cupon:
            raise HTTPException(
                status_code=400,
                detail="El cupón ya no es válido"
            )

        base_cupon = subtotal_decimal - descuento_especial_decimal
        descuento_decimal = Decimal(str(
            calcular_descuento(float(base_cupon), codigo_cupon)
        )).quantize(centavos, rounding=ROUND_HALF_UP)
        descuento_decimal = min(
            max(descuento_decimal, Decimal("0.00")),
            base_cupon
        )

    descuento_cupon_decimal = descuento_decimal
    descuento_decimal = descuento_cupon_decimal + descuento_especial_decimal
    neto = subtotal_decimal - descuento_decimal
    # Los precios de catálogo YA incluyen IVA: no se suma nada al total.
    # Solo se informa el IVA contenido (total / 1,21) como desglose.
    neto_gravado_decimal, iva_decimal = desglosar_iva_incluido(neto)
    envio_decimal = Decimal("0.00")
    direccion_envio = None
    if data.tipo_entrega == "ENVIO":
        direccion_envio = (data.direccion_envio or "").strip()
        if not direccion_envio:
            raise HTTPException(
                status_code=400,
                detail="Ingresá la dirección para calcular el envío.",
            )
        tarifa = db.envios.find_one({"_id": "tarifa_fija", "activa": True})
        if not tarifa:
            raise HTTPException(
                status_code=409,
                detail="El envío todavía no está configurado. Elegí retiro o volvé más tarde.",
            )
        try:
            envio_decimal = Decimal(str(tarifa.get("monto", 0))).quantize(centavos)
        except Exception as error:
            raise HTTPException(status_code=503, detail="La tarifa de envío no es válida.") from error
        if not envio_decimal.is_finite() or envio_decimal < 0:
            raise HTTPException(status_code=503, detail="La tarifa de envío no es válida.")

    total_decimal = neto + envio_decimal

    if medio_pago == "CUENTA_CORRIENTE":
        cuenta = medios_pago_service.cuenta_corriente_de(cliente_doc)
        if float(total_decimal) > cuenta["disponible"] + 0.001:
            raise HTTPException(
                status_code=409,
                detail=(
                    "El total supera el disponible de tu cuenta corriente "
                    f"(${cuenta['disponible']:,.2f}). Elegí otro medio de pago."
                )
            )

    claim = db.carritos.update_one(
        {
            "_id": carrito["_id"],
            "pedido_en_proceso": {"$ne": True}
        },
        {
            "$set": {"pedido_en_proceso": True}
        }
    )
    if claim.modified_count == 0:
        raise HTTPException(
            status_code=409,
            detail="El carrito ya se está convirtiendo en un pedido"
        )

    # Reserva stock con actualizaciones atómicas; revierte las reservas
    # anteriores si algún artículo dejó de tener disponibilidad.
    reservados = []
    for item in items_pedido:
        if not descontar_stock(item["codigo"], item["cantidad"]):
            for reservado in reservados:
                aumentar_stock(reservado["codigo"], reservado["cantidad"])
            db.carritos.update_one(
                {"_id": carrito["_id"]},
                {"$unset": {"pedido_en_proceso": ""}}
            )
            raise HTTPException(
                status_code=409,
                detail="Stock insuficiente para completar el pedido"
            )
        reservados.append(item)

    subtotal = float(subtotal_decimal)
    descuento = float(descuento_decimal)
    iva = float(iva_decimal)
    total = float(total_decimal)
    costo_envio = float(envio_decimal)

    pedido = {

        "cliente_email": cliente_email,

        "fecha":
        datetime.now(),

        "items": items_pedido,

        "subtotal":
        subtotal,

        "descuento":
        descuento,

        "cupon":
        codigo_cupon,

        "iva":
        iva,

        # IVA contenido en los precios (no se suma al total).
        "iva_incluido": True,

        "neto_gravado": float(neto_gravado_decimal),

        "costo_envio": costo_envio,

        "tipo_entrega": data.tipo_entrega,

        "direccion_envio": direccion_envio,

        "total":
        total,

        "medio_pago":
        medio_pago,

        "nombre_facturacion": data.nombre_facturacion,
        "dni_cuit": data.dni_cuit,
        "direccion_facturacion": data.direccion_facturacion,

        "estado":
        "PENDIENTE",

        "estado_pago":
        "PENDIENTE"
    }

    if combos_pedido:
        pedido["combos"] = combos_pedido

    if descuento_especial_decimal > 0:
        pedido["descuento_cupon"] = float(descuento_cupon_decimal)
        pedido["descuento_especial"] = float(descuento_especial_decimal)
        pedido["descuentos_aplicados"] = detalle_descuentos

    # Etapa 4: puntaje de riesgo (solo marca "revisar"; nunca frena la compra).
    antifraude = seguridad_service.configuracion_antifraude(db)
    if antifraude.get("activo"):
        riesgo = seguridad_service.evaluar_riesgo(db, cliente_doc, pedido, antifraude)
        pedido["riesgo"] = {"puntaje": riesgo["puntaje"], "motivos": riesgo["motivos"]}
        if riesgo["revisar"]:
            pedido["revision"] = {
                "estado": "PENDIENTE", "puntaje": riesgo["puntaje"],
                "motivos": riesgo["motivos"], "fecha": datetime.now(),
            }

    def revertir_reservas():
        for reservado in reservados:
            aumentar_stock(reservado["codigo"], reservado["cantidad"])
        db.carritos.update_one(
            {"_id": carrito["_id"]},
            {"$unset": {"pedido_en_proceso": ""}}
        )

    if medio_pago == "CUENTA_CORRIENTE":
        if not medios_pago_service.cargar_cuenta_corriente(db, cliente_email, total):
            revertir_reservas()
            raise HTTPException(
                status_code=409,
                detail="No se pudo cargar el pedido a tu cuenta corriente (límite de crédito)."
            )
        pedido["cuenta_corriente_cargada"] = True

    # Sello de integridad de importes (detecta cambios hechos por fuera del sistema).
    sello = seguridad_service.sellar(pedido)
    if sello:
        pedido["sello"] = sello

    try:
        resultado = db.pedidos.insert_one(pedido)
    except Exception:
        if pedido.get("cuenta_corriente_cargada"):
            try:
                cliente_actual = db.clientes.find_one({"email": cliente_email}) or {}
                db.clientes.update_one(
                    {"email": cliente_email},
                    {"$set": {"saldo_cta_cte": round(max(0.0, float(cliente_actual.get("saldo_cta_cte", 0) or 0) - total), 2)}}
                )
            except Exception:
                pass
        revertir_reservas()
        raise

    db.carritos.delete_one({"_id": carrito["_id"]})

    if codigo_cupon:
        registrar_uso_cupon(codigo_cupon)

    return {

        "ok": True,

        "pedido_id":
        str(
            resultado.inserted_id
        ),

        "descuento":
        descuento,

        "descuento_especial":
        float(descuento_especial_decimal),

        "total":
        total,

        "costo_envio":
        costo_envio,

        "medio_pago":
        medio_pago
    }
    
    
# ==========================================
# CAMBIAR ESTADO
# ==========================================

@router.put("/{pedido_id}/estado")
def cambiar_estado(
    pedido_id: str,
    estado: str,
    _: dict = Depends(verificar_admin)
):

    # Etapa 4 (control interno): el pago y la cancelación tienen sus propias
    # rutas, con motivo y auditoría. Por acá solo se mueve el estado logístico.
    estado = str(estado or "").strip().upper()
    if estado not in ESTADOS_MANUALES:
        raise HTTPException(
            status_code=400,
            detail=(
                "Estado inválido. Para marcar un pago usá \"Registrar pago\" "
                "y para cancelar, \"Cancelar\"."
            )
        )

    try:

        resultado = db.pedidos.update_one(
            {
                "_id": ObjectId(
                    pedido_id
                )
            },
            {
                "$set": {
                    "estado": estado
                }
            }
        )

    except HTTPException:
        raise
    except Exception:

        raise HTTPException(
            status_code=400,
            detail="ID de pedido inválido"
        )

    if resultado.matched_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    return {

        "ok": True,

        "estado": estado
    }


# ==========================================
# PREPARAR PEDIDO
# ==========================================

@router.put("/{pedido_id}/preparar")
def preparar_pedido(
    pedido_id: str,
    _: dict = Depends(verificar_admin)
):

    try:

        resultado = db.pedidos.update_one(

            {
                "_id": ObjectId(
                    pedido_id
                )
            },

            {
                "$set": {
                    "estado":
                    "PREPARANDO"
                }
            }
        )

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="Pedido inválido"
        )

    if resultado.matched_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    return {
        "ok": True,
        "estado": "PREPARANDO"
    }


# ==========================================
# DESPACHAR PEDIDO
# ==========================================

@router.put("/{pedido_id}/despachar")
def despachar_pedido(
    pedido_id: str,
    _: dict = Depends(verificar_admin)
):

    try:

        resultado = db.pedidos.update_one(

            {
                "_id": ObjectId(
                    pedido_id
                )
            },

            {
                "$set": {
                    "estado":
                    "DESPACHADO"
                }
            }
        )

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="Pedido inválido"
        )

    if resultado.matched_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    return {
        "ok": True,
        "estado": "DESPACHADO"
    }


# ==========================================
# ENTREGAR PEDIDO
# ==========================================

@router.put("/{pedido_id}/entregar")
def entregar_pedido(
    pedido_id: str,
    _: dict = Depends(verificar_admin)
):

    try:

        resultado = db.pedidos.update_one(

            {
                "_id": ObjectId(
                    pedido_id
                )
            },

            {
                "$set": {
                    "estado":
                    "ENTREGADO"
                }
            }
        )

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="Pedido inválido"
        )

    if resultado.matched_count == 0:

        raise HTTPException(
            status_code=404,
            detail="Pedido no encontrado"
        )

    return {
        "ok": True,
        "estado": "ENTREGADO"
    }


# ==========================================
# CANCELAR PEDIDO
# ==========================================

@router.put("/{pedido_id}/cancelar")
def cancelar_pedido(
    pedido_id: str,
    _: dict = Depends(verificar_admin)
):

    try:

        object_id = ObjectId(pedido_id)
        pedido = db.pedidos.find_one({"_id": object_id})

        if not pedido:
            raise HTTPException(
                status_code=404,
                detail="Pedido no encontrado"
            )

        if pedido.get("estado") == "CANCELADO":
            devolver_stock_pedido(pedido_id)
            return {"ok": True, "estado": "CANCELADO"}

        if pedido.get("estado_pago") == "APROBADO":
            raise HTTPException(
                status_code=409,
                detail="No se puede cancelar un pedido pagado"
            )

        resultado = db.pedidos.update_one(
            {
                "_id": object_id,
                "estado": {"$ne": "CANCELADO"},
                "estado_pago": {"$ne": "APROBADO"}
            },
            {
                "$set": {"estado": "CANCELADO"}
            }
        )

        if resultado.modified_count:
            devolver_stock_pedido(pedido_id)
            try:
                medios_pago_service.liberar_cuenta_corriente(db, dict(pedido, _id=object_id))
            except Exception:
                pass

    except HTTPException:
        raise
    except Exception:

        raise HTTPException(
            status_code=400,
            detail="Pedido inválido"
        )

    return {

        "ok": True,

        "estado":
        "CANCELADO"
    }
