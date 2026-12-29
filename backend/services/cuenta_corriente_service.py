"""Cuenta corriente por cliente (admin-hoy, pedido de Lucas 29/12/2026).

Apagada para todos por defecto: el admin la activa cliente por cliente
(``cuenta_corriente_habilitada``) con límite de crédito y plazo de pago en días
(``plazo_cta_cte_dias``, 30 por defecto). Pausarla bloquea compras nuevas a
cuenta pero el saldo y los vencimientos quedan.

Fuente de verdad del saldo: ``clientes.saldo_cta_cte`` (se actualiza con
control optimista; positivo = debe, negativo = saldo a favor). Cada cambio deja
una línea en ``cta_cte_movimientos`` (debe = pedidos y cargos; haber =
cobranzas, devoluciones, anulaciones y ajustes a favor), así se arma el estado
de cuenta con saldo acumulado.

Cada pedido a cuenta corriente guarda ``cta_cte = {plazo_dias, vencimiento,
pendiente}``. Las cobranzas se imputan a los pedidos más viejos primero; un
pedido con pendiente 0 queda con pago APROBADO.
"""

from datetime import datetime, timedelta, timezone

from bson import ObjectId

PLAZO_POR_DEFECTO = 30
TIPOS_DEBE = {"PEDIDO", "CARGO"}
TIPOS_HABER = {"COBRANZA", "DEVOLUCION", "ANULACION", "AJUSTE"}
NOMBRE_TIPO = {
    "PEDIDO": "Compra",
    "CARGO": "Cargo",
    "COBRANZA": "Pago",
    "DEVOLUCION": "Devolución",
    "ANULACION": "Pedido anulado",
    "AJUSTE": "Ajuste",
}
MEDIOS_COBRANZA = {"EFECTIVO", "TRANSFERENCIA", "MERCADOPAGO", "TARJETA", "CHEQUE", "OTRO"}


def _ahora():
    return datetime.now(timezone.utc)


def _numero(valor) -> float:
    try:
        resultado = round(float(valor or 0), 2)
    except (TypeError, ValueError):
        return 0.0
    return resultado if resultado == resultado else 0.0


def _utc(fecha):
    if not isinstance(fecha, datetime):
        return None
    return fecha.replace(tzinfo=timezone.utc) if fecha.tzinfo is None else fecha.astimezone(timezone.utc)


def plazo_de(cliente: dict | None) -> int:
    try:
        plazo = int((cliente or {}).get("plazo_cta_cte_dias") or PLAZO_POR_DEFECTO)
    except (TypeError, ValueError):
        plazo = PLAZO_POR_DEFECTO
    return max(0, min(plazo, 365))


def vencimiento_para(fecha: datetime, plazo_dias: int) -> datetime:
    return _utc(fecha) + timedelta(days=int(plazo_dias))


# ------------------------------------------
# Saldo y movimientos
# ------------------------------------------

def _mover_saldo(database, email: str, delta: float) -> float | None:
    """Suma ``delta`` al saldo con control optimista. Devuelve el saldo nuevo."""
    for _ in range(5):
        cliente = database.clientes.find_one({"email": email})
        if not isinstance(cliente, dict):
            return None
        actual = cliente.get("saldo_cta_cte", 0)
        nuevo = round(_numero(actual) + delta, 2)
        filtro = {"_id": cliente["_id"], "saldo_cta_cte": actual}
        if "saldo_cta_cte" not in cliente:
            filtro = {"_id": cliente["_id"], "saldo_cta_cte": {"$exists": False}}
        resultado = database.clientes.update_one(filtro, {"$set": {"saldo_cta_cte": nuevo}})
        if getattr(resultado, "modified_count", 0) or getattr(resultado, "matched_count", 0):
            return nuevo
    return None


def registrar_movimiento(database, email: str, tipo: str, monto: float, *, pedido_id=None,
                         detalle: str = "", medio_pago: str = "", referencia: str = "",
                         imputaciones=None, por: str = "", saldo=None) -> dict:
    monto = _numero(monto)
    movimiento = {
        "cliente_email": email,
        "fecha": _ahora(),
        "tipo": tipo,
        "debe": monto if tipo in TIPOS_DEBE else 0.0,
        "haber": monto if tipo in TIPOS_HABER else 0.0,
        "pedido_id": str(pedido_id) if pedido_id else None,
        "detalle": detalle,
        "medio_pago": medio_pago,
        "referencia": referencia,
        "imputaciones": imputaciones or [],
        "por": por,
        "saldo_despues": saldo,
    }
    try:
        resultado = database.cta_cte_movimientos.insert_one(movimiento)
        movimiento["_id"] = resultado.inserted_id
    except Exception:
        pass
    return movimiento


def datos_pedido_nuevo(cliente: dict, fecha: datetime, total: float) -> dict:
    """Campos ``cta_cte`` para un pedido que se carga a cuenta corriente."""
    plazo = plazo_de(cliente)
    return {"plazo_dias": plazo, "vencimiento": vencimiento_para(fecha, plazo), "pendiente": _numero(total)}


def movimiento_pedido(database, pedido_id, email: str, total: float):
    """Débito del pedido (el saldo ya lo sumó ``cargar_cuenta_corriente``)."""
    cliente = database.clientes.find_one({"email": email}) or {}
    return registrar_movimiento(
        database, email, "PEDIDO", total, pedido_id=pedido_id,
        detalle=f"Pedido #{str(pedido_id)[-8:].upper()}", saldo=_numero(cliente.get("saldo_cta_cte")),
    )


def acreditar_pedido(database, pedido: dict, tipo: str, *, por: str = "", medio_pago: str = "",
                     detalle: str = "", monto=None) -> float:
    """Acredita en la cuenta lo que el pedido todavía debe (anulación o pago
    del pedido) o el total (devolución). Idempotente por pedido y tipo."""
    if not isinstance(pedido, dict) or str(pedido.get("medio_pago") or "").upper() != "CUENTA_CORRIENTE":
        return 0.0
    cta = pedido.get("cta_cte") if isinstance(pedido.get("cta_cte"), dict) else None
    if tipo == "DEVOLUCION":
        if pedido.get("cta_cte_devuelto"):
            return 0.0
        importe = _numero(pedido.get("total")) if monto is None else _numero(monto)
        marca = database.pedidos.update_one(
            {"_id": pedido["_id"], "cta_cte_devuelto": {"$ne": True}},
            {"$set": {"cta_cte_devuelto": True, "cta_cte.pendiente": 0.0, "cuenta_corriente_cargada": False}},
        )
    else:
        if not pedido.get("cuenta_corriente_cargada"):
            return 0.0
        importe = _numero(cta.get("pendiente")) if cta and "pendiente" in cta else _numero(pedido.get("total"))
        marca = database.pedidos.update_one(
            {"_id": pedido["_id"], "cuenta_corriente_cargada": True},
            {"$set": {"cuenta_corriente_cargada": False, "cuenta_corriente_liberada": _ahora(),
                      "cta_cte.pendiente": 0.0}},
        )
    if not getattr(marca, "modified_count", 0) or importe <= 0:
        return 0.0
    email = pedido.get("cliente_email")
    saldo = _mover_saldo(database, email, -importe)
    textos = {"ANULACION": "Pedido anulado", "COBRANZA": "Pago del pedido", "DEVOLUCION": "Devolución del pedido"}
    registrar_movimiento(
        database, email, tipo, importe, pedido_id=pedido["_id"], por=por, medio_pago=medio_pago,
        detalle=detalle or f"{textos.get(tipo, tipo)} #{str(pedido['_id'])[-8:].upper()}", saldo=saldo,
        imputaciones=[{"pedido_id": str(pedido["_id"]), "monto": importe}] if tipo == "COBRANZA" else [],
    )
    return importe


def pedidos_abiertos(database, email: str) -> list[dict]:
    """Pedidos a cuenta corriente con algo pendiente, del más viejo al más nuevo."""
    pedidos = database.pedidos.find(
        {"cliente_email": email, "medio_pago": "CUENTA_CORRIENTE", "cuenta_corriente_cargada": True,
         "estado": {"$nin": ["CANCELADO", "RECHAZADO"]}},
        {"fecha": 1, "total": 1, "cta_cte": 1, "estado": 1, "estado_pago": 1, "cliente_email": 1, "medio_pago": 1,
         "cuenta_corriente_cargada": 1},
    ).sort("fecha", 1)
    resultado = []
    for pedido in pedidos:
        cta = pedido.get("cta_cte") if isinstance(pedido.get("cta_cte"), dict) else {}
        pendiente = _numero(cta.get("pendiente")) if "pendiente" in cta else _numero(pedido.get("total"))
        if pendiente > 0:
            resultado.append(dict(pedido, _pendiente=pendiente))
    return resultado


def imputar(pendientes: list[dict], monto: float) -> tuple[list[dict], float]:
    """Reparte ``monto`` en los pedidos (más viejo primero). Devuelve las
    imputaciones y el sobrante (queda como saldo a favor)."""
    restante = _numero(monto)
    imputaciones = []
    for pedido in pendientes:
        if restante <= 0:
            break
        aplica = round(min(restante, pedido["_pendiente"]), 2)
        if aplica <= 0:
            continue
        imputaciones.append({"pedido_id": str(pedido["_id"]), "monto": aplica,
                             "queda": round(pedido["_pendiente"] - aplica, 2)})
        restante = round(restante - aplica, 2)
    return imputaciones, restante


def registrar_cobranza(database, email: str, monto: float, medio_pago: str, *, referencia: str = "",
                       detalle: str = "", por: str = "") -> dict:
    monto = _numero(monto)
    if monto <= 0:
        raise ValueError("El importe tiene que ser mayor a cero.")
    medio = str(medio_pago or "").strip().upper()
    if medio not in MEDIOS_COBRANZA:
        raise ValueError("Medio de pago inválido.")
    pendientes = pedidos_abiertos(database, email)
    imputaciones, sobrante = imputar(pendientes, monto)
    ahora = _ahora()
    for imputacion in imputaciones:
        cambios = {"cta_cte.pendiente": imputacion["queda"]}
        if imputacion["queda"] <= 0:
            cambios.update({"estado_pago": "APROBADO", "fecha_pago": ahora, "cuenta_corriente_cargada": False,
                            "cuenta_corriente_liberada": ahora, "nota_pago": f"Cobranza cuenta corriente ({medio.lower()})"})
        database.pedidos.update_one({"_id": ObjectId(imputacion["pedido_id"])}, {"$set": cambios})
    saldo = _mover_saldo(database, email, -monto)
    movimiento = registrar_movimiento(
        database, email, "COBRANZA", monto, medio_pago=medio, referencia=referencia,
        detalle=detalle or "Pago recibido", imputaciones=imputaciones, por=por, saldo=saldo,
    )
    return {"monto": monto, "imputaciones": imputaciones, "a_favor": sobrante, "saldo": saldo,
            "movimiento_id": str(movimiento.get("_id") or "")}


def registrar_ajuste(database, email: str, ajuste: float, motivo: str, por: str = "") -> float | None:
    """Ajuste manual: positivo = cargo, negativo = a favor del cliente."""
    ajuste = _numero(ajuste)
    if not ajuste:
        return None
    saldo = _mover_saldo(database, email, ajuste)
    registrar_movimiento(database, email, "CARGO" if ajuste > 0 else "AJUSTE", abs(ajuste),
                         detalle=motivo, por=por, saldo=saldo)
    return saldo


# ------------------------------------------
# Lecturas: estado de cuenta, resumen admin, vencidas
# ------------------------------------------

def _iso(fecha):
    fecha = _utc(fecha)
    return fecha.isoformat() if fecha else None


def vencimientos(pendientes: list[dict], ahora=None) -> dict:
    ahora = ahora or _ahora()
    vencido = por_vencer = 0.0
    filas = []
    for pedido in pendientes:
        cta = pedido.get("cta_cte") if isinstance(pedido.get("cta_cte"), dict) else {}
        vence = _utc(cta.get("vencimiento")) or (_utc(pedido.get("fecha")) or ahora) + timedelta(days=PLAZO_POR_DEFECTO)
        esta_vencido = vence < ahora
        if esta_vencido:
            vencido += pedido["_pendiente"]
        else:
            por_vencer += pedido["_pendiente"]
        filas.append({
            "pedido_id": str(pedido["_id"]),
            "fecha": _iso(pedido.get("fecha")),
            "total": _numero(pedido.get("total")),
            "pendiente": pedido["_pendiente"],
            "vencimiento": _iso(vence),
            "vencido": esta_vencido,
            "dias": int((ahora - vence).total_seconds() // 86400) if esta_vencido else int((vence - ahora).total_seconds() // 86400),
        })
    proximo = next((f["vencimiento"] for f in filas if not f["vencido"]), None)
    return {"vencido": round(vencido, 2), "por_vencer": round(por_vencer, 2), "pedidos": filas,
            "proximo_vencimiento": proximo}


def resumen_cliente(database, cliente: dict, ahora=None) -> dict:
    from services.medios_pago_service import cuenta_corriente_de
    cuenta = cuenta_corriente_de(cliente)
    email = cliente.get("email", "")
    venc = vencimientos(pedidos_abiertos(database, email), ahora)
    nombre = " ".join(p for p in [str(cliente.get("nombre") or "").strip(), str(cliente.get("apellido") or "").strip()] if p)
    return {
        "email": email,
        "nombre": nombre,
        "empresa": cliente.get("empresa", ""),
        "telefono": cliente.get("telefono", ""),
        "estado_cliente": cliente.get("estado_cliente") or "",
        "plazo_dias": plazo_de(cliente),
        **cuenta,
        "pausada": cuenta["marcada"] is False and (cuenta["limite_credito"] > 0 or cuenta["saldo"] != 0),
        "vencido": venc["vencido"],
        "por_vencer": venc["por_vencer"],
        "proximo_vencimiento": venc["proximo_vencimiento"],
        "pedidos_pendientes": venc["pedidos"],
    }


def movimientos_con_saldo(database, email: str, limite: int = 500) -> list[dict]:
    filas = list(database.cta_cte_movimientos.find({"cliente_email": email}).sort("fecha", 1))[-limite:]
    saldo = 0.0
    # Si hay historia anterior a la primera línea (saldo cargado antes de los
    # movimientos), se arranca del saldo registrado en esa línea.
    if filas and filas[0].get("saldo_despues") is not None:
        primero = filas[0]
        saldo = round(_numero(primero["saldo_despues"]) - _numero(primero.get("debe")) + _numero(primero.get("haber")), 2)
    resultado = []
    for fila in filas:
        saldo = round(saldo + _numero(fila.get("debe")) - _numero(fila.get("haber")), 2)
        resultado.append({
            "_id": str(fila.get("_id")),
            "fecha": _iso(fila.get("fecha")),
            "tipo": fila.get("tipo"),
            "tipo_texto": NOMBRE_TIPO.get(fila.get("tipo"), fila.get("tipo")),
            "detalle": fila.get("detalle", ""),
            "pedido_id": fila.get("pedido_id"),
            "medio_pago": fila.get("medio_pago", ""),
            "referencia": fila.get("referencia", ""),
            "debe": _numero(fila.get("debe")),
            "haber": _numero(fila.get("haber")),
            "saldo": saldo,
            "imputaciones": fila.get("imputaciones") or [],
        })
    return resultado


def estado_de_cuenta(database, cliente: dict, para_cliente: bool = False) -> dict:
    datos = resumen_cliente(database, cliente)
    movimientos = movimientos_con_saldo(database, cliente.get("email", ""))
    if para_cliente:
        for movimiento in movimientos:
            movimiento.pop("referencia", None)
    datos["saldo_inicial"] = round(movimientos[0]["saldo"] - movimientos[0]["debe"] + movimientos[0]["haber"], 2) if movimientos else datos["saldo"]
    datos["movimientos"] = movimientos
    datos["generado"] = _iso(_ahora())
    return datos


def filtro_cuentas() -> dict:
    return {"rol": {"$ne": "ADMIN"}, "$or": [
        {"cuenta_corriente_habilitada": True},
        {"saldo_cta_cte": {"$gt": 0}},
        {"saldo_cta_cte": {"$lt": 0}},
        {"limite_credito": {"$gt": 0}},
    ]}


def cuentas_vencidas(database, ahora=None) -> list[dict]:
    """Para la bandeja Hoy: clientes con algo vencido, el mayor primero."""
    ahora = ahora or _ahora()
    emails = set()
    for pedido in database.pedidos.find(
        {"medio_pago": "CUENTA_CORRIENTE", "cuenta_corriente_cargada": True,
         "estado": {"$nin": ["CANCELADO", "RECHAZADO"]}},
        {"cliente_email": 1, "cta_cte": 1, "fecha": 1},
    ):
        cta = pedido.get("cta_cte") if isinstance(pedido.get("cta_cte"), dict) else {}
        vence = _utc(cta.get("vencimiento")) or ((_utc(pedido.get("fecha")) or ahora) + timedelta(days=PLAZO_POR_DEFECTO))
        if vence < ahora:
            emails.add(pedido.get("cliente_email"))
    filas = []
    for email in emails:
        cliente = database.clientes.find_one({"email": email})
        if not isinstance(cliente, dict):
            continue
        resumen = resumen_cliente(database, cliente, ahora)
        if resumen["vencido"] > 0:
            filas.append({k: resumen[k] for k in ("email", "nombre", "empresa", "telefono", "saldo", "vencido")})
    return sorted(filas, key=lambda f: -f["vencido"])


def mensaje_whatsapp(resumen: dict, enlace: str = "") -> str:
    nombre = (resumen.get("nombre") or "").split(" ")[0]
    saludo = f"Hola {nombre}" if nombre else "Hola"

    def pesos(v):
        texto = f"{_numero(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"$ {texto}"

    partes = [f"{saludo}, te paso el estado de tu cuenta corriente en R.A.P.E.L.",
              f"Saldo: {pesos(resumen.get('saldo'))}."]
    if _numero(resumen.get("vencido")) > 0:
        partes.append(f"Vencido: {pesos(resumen.get('vencido'))}.")
    if enlace:
        partes.append(f"Podés verlo y descargarlo en {enlace}")
    partes.append("¡Gracias!")
    return " ".join(partes)
