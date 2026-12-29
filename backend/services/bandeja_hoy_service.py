"""Bandeja "Hoy" del panel admin y ficha de pedido (admin-hoy, 29/12/2026).

La bandeja junta en UNA consulta a ``pedidos`` (con proyección chica, sin
renglones ni catálogo) los pedidos abiertos y los reparte en cuatro grupos:

- nuevos:        pendientes o pagados que el admin todavía no revisó
                 (no abrió la ficha ni tocó ninguna acción).
- para_preparar: pagados que todavía no salieron (PENDIENTE/PAGADO/PREPARANDO
                 con pago APROBADO).
- por_cobrar:    sin pago aprobado y no cancelados (incluye entregados en
                 cuenta corriente), del más viejo al más nuevo, con antigüedad.
- para_entregar: despachados (envío en camino o listo para retirar).

Un pedido puede estar en "nuevos" y además en otro grupo: "nuevos" es una
bandeja de entrada; los otros tres son la cola de trabajo.

Índices sugeridos (scripts/migracion_paginacion.py): pedidos (estado, fecha) y
pedidos (estado_pago, estado). Con ellos la consulta toca sólo los abiertos.
"""

from datetime import datetime, timezone

ESTADOS_ABIERTOS = ["PENDIENTE", "PAGADO", "PREPARANDO", "DESPACHADO"]
# Los pedidos a cuenta corriente se cobran desde la cuenta (Cuentas corrientes).
PAGOS_SIN_COBRAR_EXCLUIDOS = ["APROBADO", "DEVUELTO", "CUENTA_CORRIENTE"]
PAGOS_PARA_PREPARAR = ("APROBADO", "CUENTA_CORRIENTE")
GRUPOS = ("nuevos", "para_preparar", "por_cobrar", "para_entregar")
LIMITE_POR_GRUPO = 8
LIMITE_MAXIMO = 50

# Lo único que la bandeja trae de cada pedido (nada de items ni comprobantes).
PROYECCION_BANDEJA = {
    "fecha": 1, "cliente_email": 1, "nombre_facturacion": 1, "total": 1,
    "estado": 1, "estado_pago": 1, "medio_pago": 1, "tipo_entrega": 1,
    "direccion_envio": 1, "visto_admin": 1, "revision": 1, "arca": 1,
    "fecha_pago": 1, "fecha_preparando": 1, "fecha_despachado": 1, "cta_cte": 1,
}


def filtro_bandeja() -> dict:
    """Pedidos abiertos + entregados que todavía no se cobraron."""
    return {"$or": [
        {"estado": {"$in": ESTADOS_ABIERTOS}},
        {"estado": "ENTREGADO", "estado_pago": {"$nin": PAGOS_SIN_COBRAR_EXCLUIDOS}},
    ]}


def _mayus(valor) -> str:
    return str(valor or "").strip().upper()


def _como_utc(fecha):
    """Las fechas viejas se guardaron sin zona (hora del servidor = UTC)."""
    if not isinstance(fecha, datetime):
        return None
    if fecha.tzinfo is None:
        return fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone(timezone.utc)


def horas_desde(fecha, ahora=None) -> float | None:
    fecha = _como_utc(fecha)
    if fecha is None:
        return None
    ahora = ahora or datetime.now(timezone.utc)
    return max(0.0, round((ahora - fecha).total_seconds() / 3600, 1))


def grupos_de(pedido: dict) -> list[str]:
    estado = _mayus(pedido.get("estado")) or "PENDIENTE"
    pago = _mayus(pedido.get("estado_pago")) or "PENDIENTE"
    grupos = []
    if estado in ("PENDIENTE", "PAGADO") and not pedido.get("visto_admin"):
        grupos.append("nuevos")
    if pago in PAGOS_PARA_PREPARAR and estado in ("PENDIENTE", "PAGADO", "PREPARANDO"):
        grupos.append("para_preparar")
    if pago not in PAGOS_SIN_COBRAR_EXCLUIDOS and estado in ESTADOS_ABIERTOS + ["ENTREGADO"]:
        grupos.append("por_cobrar")
    if estado == "DESPACHADO":
        grupos.append("para_entregar")
    return grupos


def _iso(valor):
    fecha = _como_utc(valor)
    return fecha.isoformat() if fecha else None


def fila(pedido: dict, cliente: dict | None, ahora=None) -> dict:
    cliente = cliente if isinstance(cliente, dict) else {}
    nombre = " ".join(
        p for p in [str(cliente.get("nombre") or "").strip(), str(cliente.get("apellido") or "").strip()] if p
    )
    arca = pedido.get("arca") if isinstance(pedido.get("arca"), dict) else {}
    revision = pedido.get("revision") if isinstance(pedido.get("revision"), dict) else {}
    return {
        "_id": str(pedido.get("_id")),
        "fecha": _iso(pedido.get("fecha")),
        "horas": horas_desde(pedido.get("fecha"), ahora),
        "cliente_email": pedido.get("cliente_email", ""),
        "cliente_nombre": nombre or str(pedido.get("nombre_facturacion") or "").strip(),
        "cliente_empresa": str(cliente.get("empresa") or "").strip(),
        "cliente_telefono": str(cliente.get("telefono") or "").strip(),
        "cliente_tipo": "B2B" if _mayus(cliente.get("tipo")) == "B2B" else "B2C",
        "total": pedido.get("total", 0) or 0,
        "estado": _mayus(pedido.get("estado")) or "PENDIENTE",
        "estado_pago": _mayus(pedido.get("estado_pago")) or "PENDIENTE",
        "medio_pago": pedido.get("medio_pago", ""),
        "tipo_entrega": _mayus(pedido.get("tipo_entrega")) or "RETIRO",
        "direccion_envio": pedido.get("direccion_envio") or "",
        "visto": bool(pedido.get("visto_admin")),
        "revisar": _mayus(revision.get("estado")) == "PENDIENTE",
        # Para el botón Factura ARCA (emitir / ver PDF) sin pedir el pedido entero.
        "arca": {k: arca.get(k) for k in ("estado", "cae", "cae_vencimiento", "letra", "numero_fiscal", "ambiente") if k in arca} or None,
    }


def armar_bandeja(pedidos, clientes_por_email: dict, limite: int = LIMITE_POR_GRUPO, ahora=None) -> dict:
    """Reparte los pedidos (ya ordenados del más viejo al más nuevo)."""
    ahora = ahora or datetime.now(timezone.utc)
    resultado = {g: {"total": 0, "monto": 0.0, "pedidos": []} for g in GRUPOS}
    for pedido in pedidos:
        grupos = grupos_de(pedido)
        if not grupos:
            continue
        datos = fila(pedido, clientes_por_email.get(pedido.get("cliente_email")), ahora)
        for grupo in grupos:
            bloque = resultado[grupo]
            bloque["total"] += 1
            try:
                bloque["monto"] += float(datos["total"] or 0)
            except (TypeError, ValueError):
                pass
            bloque["pedidos"].append(datos)
    for grupo, bloque in resultado.items():
        bloque["monto"] = round(bloque["monto"], 2)
        # Nuevos: el más reciente arriba. El resto es cola: el más viejo primero.
        if grupo == "nuevos":
            bloque["pedidos"].reverse()
        bloque["pedidos"] = bloque["pedidos"][:limite]
    return resultado


# ------------------------------------------
# Ficha: historial de estados
# ------------------------------------------

_PASOS = [
    ("fecha", "Pedido recibido"),
    ("fecha_pago", "Pago registrado"),
    ("fecha_preparando", "En preparación"),
    ("fecha_despachado", "Despachado"),
    ("fecha_entregado", "Entregado"),
    ("fecha_cancelado", "Cancelado"),
]

_TEXTO_ESTADO = {
    "PENDIENTE": "Pendiente", "PAGADO": "Pagado", "PREPARANDO": "En preparación",
    "DESPACHADO": "Despachado", "ENTREGADO": "Entregado", "CANCELADO": "Cancelado",
    "RECHAZADO": "Pago rechazado",
}


_PASO_DE_ESTADO = {
    "PREPARANDO": "En preparación", "DESPACHADO": "Despachado",
    "ENTREGADO": "Entregado", "CANCELADO": "Cancelado",
}


def historial(pedido: dict, auditoria=()) -> list[dict]:
    """Línea de tiempo del pedido: fechas guardadas + quién lo hizo (Auditoría)."""
    retiro = _mayus(pedido.get("tipo_entrega")) != "ENVIO"
    eventos = []
    por_texto = {}
    for campo, texto in _PASOS:
        fecha = _como_utc(pedido.get(campo))
        if fecha:
            evento = {"fecha": fecha, "texto": texto, "por": "", "motivo": ""}
            eventos.append(evento)
            por_texto[texto] = evento
    devolucion = pedido.get("devolucion") if isinstance(pedido.get("devolucion"), dict) else None
    if devolucion and _como_utc(devolucion.get("fecha")):
        evento = {"fecha": _como_utc(devolucion.get("fecha")), "texto": "Pago devuelto",
                  "por": devolucion.get("por", ""), "motivo": devolucion.get("motivo", "")}
        eventos.append(evento)
        por_texto["Pago devuelto"] = evento
    for linea in auditoria or ():
        if not isinstance(linea, dict):
            continue
        fecha = _como_utc(linea.get("fecha"))
        if not fecha:
            continue
        accion = str(linea.get("accion") or "")
        despues = linea.get("despues") if isinstance(linea.get("despues"), dict) else {}
        if accion in ("marcar_pagado", "pago_manual"):
            texto = "Pago registrado"
        elif accion == "devolver":
            texto = "Pago devuelto"
        elif accion == "estado":
            nuevo = _mayus(despues.get("estado"))
            texto = _PASO_DE_ESTADO.get(nuevo) or f"Pasó a {_TEXTO_ESTADO.get(nuevo, nuevo.lower())}"
        else:
            texto = accion.replace("_", " ").capitalize()
        existente = por_texto.get(texto)
        if existente is not None and not existente["por"]:
            # La fecha ya estaba guardada en el pedido: sumamos quién y por qué.
            existente["por"] = linea.get("usuario", "")
            existente["motivo"] = existente["motivo"] or (linea.get("motivo") or "")
            continue
        if existente is not None:
            continue
        evento = {"fecha": fecha, "texto": texto, "por": linea.get("usuario", ""), "motivo": linea.get("motivo") or ""}
        eventos.append(evento)
        por_texto[texto] = evento
    if retiro:
        for evento in eventos:
            if evento["texto"] == "Despachado":
                evento["texto"] = "Listo para retirar"
    eventos.sort(key=lambda e: e["fecha"])
    return [dict(e, fecha=e["fecha"].isoformat()) for e in eventos]
