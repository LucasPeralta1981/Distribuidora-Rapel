"""Etapa 4: medios de pago configurables y cuenta corriente.

La configuración vive en ``configuracion`` (documento ``_id: "medios_pago"``).
Sin documento, la tienda se comporta como antes: efectivo y Mercado Pago (este
último solo si sus variables están cargadas). Transferencia y cuenta corriente
arrancan apagadas hasta que el administrador las active.
"""

import copy
from datetime import datetime, timezone

from services.mercadopago_service import mp_configurado

ID_MEDIOS = "medios_pago"

MEDIOS = ("MERCADOPAGO", "TRANSFERENCIA", "EFECTIVO", "CUENTA_CORRIENTE")

NOMBRES = {
    "MERCADOPAGO": "Mercado Pago (tarjeta de crédito/débito, cuotas o dinero en cuenta)",
    "TRANSFERENCIA": "Transferencia bancaria",
    "EFECTIVO": "Efectivo al retirar",
    "CUENTA_CORRIENTE": "Cuenta corriente",
}

PREDETERMINADO = {
    "MERCADOPAGO": {"activo": True, "instrucciones": "Vas a pagar en el sitio seguro de Mercado Pago."},
    "TRANSFERENCIA": {
        "activo": False,
        "instrucciones": "Transferí el total y subí el comprobante desde tu pedido.",
        "cbu": "", "alias": "", "titular": "", "banco": "", "cuit": "",
    },
    "EFECTIVO": {"activo": True, "instrucciones": "Pagás en efectivo al retirar el pedido."},
    "CUENTA_CORRIENTE": {
        "activo": False,
        "instrucciones": "El total se carga a tu cuenta corriente mayorista.",
    },
}

CAMPOS_TEXTO = ("instrucciones", "cbu", "alias", "titular", "banco", "cuit")


def _dict(valor) -> dict:
    return valor if isinstance(valor, dict) else {}


def configuracion_medios(database) -> dict:
    """Mezcla lo guardado con los valores por defecto. Nunca falla."""
    try:
        guardado = _dict(database.configuracion.find_one({"_id": ID_MEDIOS}))
    except Exception:
        guardado = {}
    resultado = copy.deepcopy(PREDETERMINADO)
    for medio in MEDIOS:
        propio = _dict(guardado.get(medio))
        if isinstance(propio.get("activo"), bool):
            resultado[medio]["activo"] = propio["activo"]
        for campo in CAMPOS_TEXTO:
            if campo in resultado[medio] and isinstance(propio.get(campo), str):
                resultado[medio][campo] = propio[campo]
    return resultado


def guardar_configuracion_medios(database, cambios: dict, usuario_email: str) -> dict:
    actual = configuracion_medios(database)
    nuevo = copy.deepcopy(actual)
    for medio, valores in (cambios or {}).items():
        medio = str(medio).upper()
        if medio not in MEDIOS or not isinstance(valores, dict):
            continue
        if isinstance(valores.get("activo"), bool):
            nuevo[medio]["activo"] = valores["activo"]
        for campo in CAMPOS_TEXTO:
            if campo in nuevo[medio] and isinstance(valores.get(campo), str):
                nuevo[medio][campo] = valores[campo].strip()[:1000]
    documento = {m: nuevo[m] for m in MEDIOS}
    documento["actualizado"] = datetime.now(timezone.utc)
    documento["actualizado_por"] = usuario_email
    database.configuracion.update_one({"_id": ID_MEDIOS}, {"$set": documento}, upsert=True)
    return actual, nuevo


# ==========================================
# CUENTA CORRIENTE
# ==========================================

def _numero(valor) -> float:
    try:
        return round(float(valor or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def cuenta_corriente_de(cliente: dict | None) -> dict:
    """Estado de la cuenta corriente de un cliente (habilitada, límite, saldo, disponible)."""
    cliente = _dict(cliente)
    limite = _numero(cliente.get("limite_credito"))
    saldo = _numero(cliente.get("saldo_cta_cte"))
    estado = str(cliente.get("estado_cliente") or "").upper()
    habilitada = (
        cliente.get("cuenta_corriente_habilitada") is True
        and limite > 0
        and cliente.get("activo", True) is not False
        and estado not in {"MOROSO", "BLOQUEADO", "INACTIVO"}
    )
    return {
        "habilitada": habilitada,
        "marcada": cliente.get("cuenta_corriente_habilitada") is True,
        "limite_credito": limite,
        "saldo": saldo,
        "disponible": round(max(0.0, limite - saldo), 2),
    }


def cargar_cuenta_corriente(database, cliente_email: str, monto: float) -> bool:
    """Suma ``monto`` al saldo si entra en el límite (control optimista, sin carreras)."""
    for _ in range(3):
        cliente = database.clientes.find_one({"email": cliente_email})
        estado = cuenta_corriente_de(cliente)
        if not estado["habilitada"] or monto > estado["disponible"] + 0.001:
            return False
        saldo_actual = cliente.get("saldo_cta_cte", 0)
        filtro = {"_id": cliente["_id"], "saldo_cta_cte": saldo_actual}
        if "saldo_cta_cte" not in cliente:
            filtro = {"_id": cliente["_id"], "saldo_cta_cte": {"$exists": False}}
        resultado = database.clientes.update_one(
            filtro, {"$set": {"saldo_cta_cte": round(estado["saldo"] + monto, 2)}}
        )
        if getattr(resultado, "modified_count", 0):
            return True
    return False


def liberar_cuenta_corriente(database, pedido: dict | None, tipo: str = "ANULACION", por: str = "",
                             medio_pago: str = "") -> bool:
    """Acredita en la cuenta lo que el pedido debía (se pagó o se canceló). Idempotente.

    admin-hoy: deja la línea en el estado de cuenta (cta_cte_movimientos) y
    descuenta sólo lo pendiente (si ya hubo cobranzas parciales).
    """
    pedido = _dict(pedido)
    if pedido.get("medio_pago") != "CUENTA_CORRIENTE" or not pedido.get("cuenta_corriente_cargada"):
        return False
    from services import cuenta_corriente_service
    actual = database.pedidos.find_one({"_id": pedido.get("_id")})
    if isinstance(actual, dict):
        return cuenta_corriente_service.acreditar_pedido(database, actual, tipo, por=por, medio_pago=medio_pago) > 0
    return _liberar_viejo(database, pedido)


def _liberar_viejo(database, pedido: dict) -> bool:
    """Camino anterior (sin el pedido en la base): sólo descuenta el saldo."""
    marcado = database.pedidos.update_one(
        {"_id": pedido["_id"], "cuenta_corriente_cargada": True},
        {"$set": {"cuenta_corriente_cargada": False,
                  "cuenta_corriente_liberada": datetime.now(timezone.utc)}},
    )
    if not getattr(marcado, "modified_count", 0):
        return False
    monto = _numero(pedido.get("total"))
    for _ in range(3):
        cliente = database.clientes.find_one({"email": pedido.get("cliente_email")})
        if not isinstance(cliente, dict):
            return False
        saldo_actual = cliente.get("saldo_cta_cte", 0)
        nuevo = round(max(0.0, _numero(saldo_actual) - monto), 2)
        resultado = database.clientes.update_one(
            {"_id": cliente["_id"], "saldo_cta_cte": saldo_actual},
            {"$set": {"saldo_cta_cte": nuevo}},
        )
        if getattr(resultado, "modified_count", 0):
            return True
    return False


# ==========================================
# MEDIOS DISPONIBLES PARA UN CLIENTE
# ==========================================

def medios_disponibles(database, cliente: dict | None) -> list[dict]:
    configuracion = configuracion_medios(database)
    disponibles = []
    for medio in MEDIOS:
        datos = configuracion[medio]
        # admin-hoy: la cuenta corriente se habilita cliente por cliente (con
        # límite); no depende del interruptor general de medios de pago.
        if not datos.get("activo") and medio != "CUENTA_CORRIENTE":
            continue
        fila = {"codigo": medio, "nombre": NOMBRES[medio], "instrucciones": datos.get("instrucciones", "")}
        if medio == "MERCADOPAGO" and not mp_configurado():
            continue
        if medio == "CUENTA_CORRIENTE":
            cuenta = cuenta_corriente_de(cliente)
            if not cuenta["habilitada"]:
                continue
            fila["disponible"] = cuenta["disponible"]
        disponibles.append(fila)
    return disponibles


def datos_transferencia(database) -> dict:
    datos = configuracion_medios(database)["TRANSFERENCIA"]
    return {k: datos.get(k, "") for k in ("instrucciones", "cbu", "alias", "titular", "banco", "cuit")}
