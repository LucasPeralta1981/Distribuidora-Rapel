"""Etapa 3: cálculos de gestión (rentabilidad y proyección). Funciones puras."""

from collections import defaultdict
from datetime import date, datetime

ESTADOS_EXCLUIDOS = {"CANCELADO", "RECHAZADO"}
CATEGORIAS_GASTO = ("fijos", "fletes", "comisiones", "impuestos", "servicios", "otros")


def _numero(valor) -> float:
    try:
        resultado = float(valor or 0)
    except (TypeError, ValueError):
        return 0.0
    return resultado if resultado == resultado else 0.0  # NaN → 0


def mes_de(fecha) -> str | None:
    if isinstance(fecha, (datetime, date)):
        return f"{fecha.year:04d}-{fecha.month:02d}"
    if isinstance(fecha, str) and len(fecha) >= 7:
        try:
            return mes_de(datetime.fromisoformat(fecha.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def sumar_meses(mes: str, cantidad: int) -> str:
    anio, numero = (int(x) for x in mes.split("-"))
    total = anio * 12 + (numero - 1) + cantidad
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def meses_hasta(ultimo: str, cantidad: int) -> list[str]:
    return [sumar_meses(ultimo, -i) for i in range(cantidad - 1, -1, -1)]


def pedido_cuenta_como_venta(pedido: dict) -> bool:
    return str(pedido.get("estado", "")).upper() not in ESTADOS_EXCLUIDOS


def costos_por_codigo(productos: list[dict], ofertas: list[dict]) -> dict[str, float]:
    """Mejor costo conocido por código: ofertas del grupo (maestro + vinculados) o precio_costo."""
    maestro_de = {p.get("codigo"): (p.get("maestro_codigo") or p.get("codigo")) for p in productos}
    costo_grupo: dict[str, float] = {}
    for oferta in ofertas:
        costo = _numero(oferta.get("costo"))
        if costo <= 0 or oferta.get("activo") is False:
            continue
        codigo = oferta.get("producto_codigo")
        grupo = maestro_de.get(codigo, codigo)
        costo_grupo[grupo] = min(costo, costo_grupo.get(grupo, costo))
    resultado = {}
    for producto in productos:
        codigo = producto.get("codigo")
        costo = costo_grupo.get(maestro_de.get(codigo, codigo))
        if costo is None and _numero(producto.get("precio_costo")) > 0:
            costo = _numero(producto.get("precio_costo"))
        if costo is not None:
            resultado[codigo] = costo
    return resultado


def gasto_en_mes(gasto: dict, mes: str) -> float:
    inicio = mes_de(gasto.get("fecha"))
    if not inicio:
        return 0.0
    monto = _numero(gasto.get("monto"))
    if not gasto.get("recurrente"):
        return monto if inicio == mes else 0.0
    fin = mes_de(gasto.get("hasta")) if gasto.get("hasta") else None
    if mes < inicio or (fin and mes > fin):
        return 0.0
    return monto


def rentabilidad_mensual(pedidos: list[dict], gastos: list[dict], costos: dict[str, float],
                         meses: list[str]) -> dict:
    filas = {m: {"mes": m, "pedidos": 0, "ventas": 0.0, "envios": 0.0, "descuentos": 0.0,
                 "ventas_mercaderia": 0.0, "venta_con_costo": 0.0, "costo_mercaderia": 0.0,
                 "gastos": 0.0, "gastos_por_categoria": defaultdict(float)} for m in meses}
    for pedido in pedidos:
        if not pedido_cuenta_como_venta(pedido):
            continue
        mes = mes_de(pedido.get("fecha"))
        if mes not in filas:
            continue
        fila = filas[mes]
        fila["pedidos"] += 1
        fila["ventas"] += _numero(pedido.get("total"))
        fila["envios"] += _numero(pedido.get("costo_envio"))
        fila["descuentos"] += _numero(pedido.get("descuento"))
        subtotal = _numero(pedido.get("subtotal"))
        factor = (1 - _numero(pedido.get("descuento")) / subtotal) if subtotal > 0 else 1
        for item in pedido.get("items", []) or []:
            cantidad = _numero(item.get("cantidad"))
            venta_item = _numero(item.get("subtotal")) * factor
            fila["ventas_mercaderia"] += venta_item
            costo = _numero(item.get("costo_unitario")) or costos.get(item.get("codigo"))
            if costo:
                fila["venta_con_costo"] += venta_item
                fila["costo_mercaderia"] += costo * cantidad

    for gasto in gastos:
        for mes, fila in filas.items():
            monto = gasto_en_mes(gasto, mes)
            if monto:
                fila["gastos"] += monto
                fila["gastos_por_categoria"][gasto.get("categoria", "otros")] += monto

    resultado_filas = []
    for mes in meses:
        fila = filas[mes]
        ventas_merc = fila["ventas_mercaderia"]
        resultado = fila["ventas"] - fila["envios"] - fila["costo_mercaderia"] - fila["gastos"]
        base_margen = fila["ventas"] - fila["envios"]
        resultado_filas.append({
            **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in fila.items() if k != "gastos_por_categoria"},
            "gastos_por_categoria": {k: round(v, 2) for k, v in fila["gastos_por_categoria"].items()},
            "cobertura_costo_pct": round(fila["venta_con_costo"] / ventas_merc * 100, 1) if ventas_merc else None,
            "resultado": round(resultado, 2),
            "margen_pct": round(resultado / base_margen * 100, 1) if base_margen else None,
        })

    total = {k: round(sum(f[k] for f in resultado_filas), 2)
             for k in ("ventas", "envios", "descuentos", "ventas_mercaderia", "venta_con_costo",
                       "costo_mercaderia", "gastos", "resultado")}
    total["pedidos"] = sum(f["pedidos"] for f in resultado_filas)
    base = total["ventas"] - total["envios"]
    total["margen_pct"] = round(total["resultado"] / base * 100, 1) if base else None
    total["cobertura_costo_pct"] = (
        round(total["venta_con_costo"] / total["ventas_mercaderia"] * 100, 1) if total["ventas_mercaderia"] else None
    )
    return {"meses": resultado_filas, "total": total}


def tendencia_lineal(valores: list[float]) -> tuple[float, float]:
    """Pendiente y ordenada (mínimos cuadrados) con x = 0..n-1."""
    n = len(valores)
    if n == 0:
        return 0.0, 0.0
    if n == 1:
        return 0.0, valores[0]
    media_x = (n - 1) / 2
    media_y = sum(valores) / n
    numerador = sum((i - media_x) * (v - media_y) for i, v in enumerate(valores))
    denominador = sum((i - media_x) ** 2 for i in range(n))
    pendiente = numerador / denominador if denominador else 0.0
    return pendiente, media_y - pendiente * media_x


def proyectar(valores: list[float], meses_futuros: int = 3, metodo: str = "tendencia",
              escenario_pct: float = 0.0) -> list[float]:
    factor = 1 + escenario_pct / 100
    if not valores:
        return [0.0] * meses_futuros
    if metodo == "promedio":
        ventana = valores[-3:]
        base = sum(ventana) / len(ventana)
        return [round(max(0.0, base * factor), 2) for _ in range(meses_futuros)]
    pendiente, ordenada = tendencia_lineal(valores)
    n = len(valores)
    return [round(max(0.0, (ordenada + pendiente * (n + i)) * factor), 2) for i in range(meses_futuros)]
