"""Gastos de la empresa (admin-hoy, pedido de Lucas 29/12/2026). Funciones puras.

Colección ``gastos_empresa`` (una fila por gasto real de un mes):
- fecha (datetime 00:00), mes ("AAAA-MM"), categoria (id), proveedor, descripcion
- importe_total (con IVA), iva (crédito fiscal discriminado, opcional), medio_pago
- comprobante {url, tipo: imagen|pdf, nombre} (Cloudinary)
- fijo_mensual (bool): el gasto se repite cada mes. Las copias de los meses
  siguientes llevan ``origen_fijo_id`` (el gasto original) y su ``mes``; un
  índice único parcial (origen_fijo_id, mes) y el control previo evitan duplicados.
- activo (baja lógica: False + baja_fecha/baja_por). Nada se borra.

Las categorías se guardan en ``configuracion`` (_id "categorias_gasto_empresa")
y se pueden editar; una categoría en uso no se borra, se desactiva.
"""

import csv
import io
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime

ID_CONFIG_CATEGORIAS = "categorias_gasto_empresa"

CATEGORIAS_INICIALES = [
    {"id": "internet", "nombre": "Internet"},
    {"id": "celular", "nombre": "Celular"},
    {"id": "fletes", "nombre": "Fletes"},
    {"id": "combustible", "nombre": "Combustible"},
    {"id": "publicidad", "nombre": "Publicidad"},
    {"id": "capacitacion", "nombre": "Capacitación"},
    {"id": "ia", "nombre": "IA y herramientas digitales"},
    {"id": "otros", "nombre": "Otros"},
]

MEDIOS_PAGO = {
    "EFECTIVO": "Efectivo",
    "TRANSFERENCIA": "Transferencia",
    "DEBITO": "Tarjeta de débito",
    "CREDITO": "Tarjeta de crédito",
    "MERCADOPAGO": "Mercado Pago",
    "DEBITO_AUTOMATICO": "Débito automático",
    "OTRO": "Otro",
}

# Tope de meses que se generan de una vez (por si un gasto fijo es muy viejo).
MAXIMO_MESES_A_GENERAR = 24


def _numero(valor) -> float:
    try:
        resultado = float(valor or 0)
    except (TypeError, ValueError):
        return 0.0
    return resultado if resultado == resultado else 0.0


def slug(texto: str) -> str:
    base = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")
    return base[:40] or "categoria"


def mes_de(fecha) -> str | None:
    if isinstance(fecha, (datetime, date)):
        return f"{fecha.year:04d}-{fecha.month:02d}"
    return None


def mes_valido(mes: str) -> bool:
    return bool(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(mes or "")))


def sumar_meses(mes: str, cantidad: int) -> str:
    anio, numero = (int(x) for x in mes.split("-"))
    total = anio * 12 + (numero - 1) + cantidad
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def rango_mes(mes: str) -> tuple[datetime, datetime]:
    anio, numero = (int(x) for x in mes.split("-"))
    inicio = datetime(anio, numero, 1)
    siguiente = sumar_meses(mes, 1)
    a2, m2 = (int(x) for x in siguiente.split("-"))
    return inicio, datetime(a2, m2, 1)


def fecha_en_mes(original: datetime, mes: str) -> datetime:
    """Mismo día del mes que el original (o el último día si el mes es más corto)."""
    inicio, fin = rango_mes(mes)
    ultimo_dia = (fin - inicio).days
    return datetime(inicio.year, inicio.month, min(original.day, ultimo_dia))


def meses_a_generar(plantilla: dict, existentes: set[str], hasta_mes: str) -> list[str]:
    """Meses (después del original y hasta ``hasta_mes``) que todavía no tienen copia."""
    if not plantilla.get("fijo_mensual") or plantilla.get("activo") is False:
        return []
    inicio = plantilla.get("mes") or mes_de(plantilla.get("fecha"))
    if not inicio or not mes_valido(hasta_mes) or inicio >= hasta_mes:
        return []
    fin = plantilla.get("fijo_hasta")
    meses = []
    mes = sumar_meses(inicio, 1)
    while mes <= hasta_mes and len(meses) < MAXIMO_MESES_A_GENERAR:
        if fin and mes > fin:
            break
        if mes not in existentes:
            meses.append(mes)
        mes = sumar_meses(mes, 1)
    return meses


def copia_para_mes(plantilla: dict, mes: str, ahora: datetime) -> dict:
    campos = ("categoria", "proveedor", "descripcion", "importe_total", "iva", "medio_pago")
    copia = {k: plantilla.get(k) for k in campos}
    copia.update({
        "fecha": fecha_en_mes(plantilla["fecha"], mes),
        "mes": mes,
        "origen_fijo_id": str(plantilla["_id"]),
        "fijo_mensual": False,
        "generado_automatico": True,
        "comprobante": None,
        "activo": True,
        "creado_en": ahora,
    })
    return copia


def resumen_mes(gastos, categorias: list[dict]) -> dict:
    """Totales del mes por categoría (sólo gastos activos)."""
    nombres = {c["id"]: c["nombre"] for c in categorias}
    por_categoria = defaultdict(lambda: {"total": 0.0, "iva": 0.0, "cantidad": 0})
    total = iva = 0.0
    cantidad = 0
    for gasto in gastos:
        if gasto.get("activo") is False:
            continue
        importe = _numero(gasto.get("importe_total"))
        credito = _numero(gasto.get("iva"))
        fila = por_categoria[gasto.get("categoria") or "otros"]
        fila["total"] += importe
        fila["iva"] += credito
        fila["cantidad"] += 1
        total += importe
        iva += credito
        cantidad += 1
    categorias_ordenadas = sorted(por_categoria.items(), key=lambda x: -x[1]["total"])
    return {
        "total": round(total, 2),
        "iva_credito_fiscal": round(iva, 2),
        "neto": round(total - iva, 2),
        "cantidad": cantidad,
        "por_categoria": [
            {"categoria": cid, "nombre": nombres.get(cid, cid), "total": round(f["total"], 2),
             "iva": round(f["iva"], 2), "cantidad": f["cantidad"]}
            for cid, f in categorias_ordenadas
        ],
    }


def _pesos_csv(valor) -> str:
    # Formato argentino para que Excel en español lo lea como número: 1234,56
    return f"{_numero(valor):.2f}".replace(".", ",")


def csv_contador(gastos, categorias: list[dict]) -> str:
    """CSV (separado por ; con BOM, abre directo en Excel en español)."""
    nombres = {c["id"]: c["nombre"] for c in categorias}
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(["Fecha", "Categoría", "Proveedor", "Descripción", "Neto", "IVA (crédito fiscal)",
                       "Total", "Medio de pago", "Gasto fijo", "Comprobante"])
    total = iva = 0.0
    for gasto in sorted((g for g in gastos if g.get("activo") is not False), key=lambda g: g.get("fecha") or datetime.min):
        importe = _numero(gasto.get("importe_total"))
        credito = _numero(gasto.get("iva"))
        total += importe
        iva += credito
        fecha = gasto.get("fecha")
        comprobante = gasto.get("comprobante") if isinstance(gasto.get("comprobante"), dict) else {}
        escritor.writerow([
            fecha.strftime("%d/%m/%Y") if isinstance(fecha, datetime) else "",
            nombres.get(gasto.get("categoria"), gasto.get("categoria") or ""),
            gasto.get("proveedor") or "",
            gasto.get("descripcion") or "",
            _pesos_csv(importe - credito),
            _pesos_csv(credito),
            _pesos_csv(importe),
            MEDIOS_PAGO.get(str(gasto.get("medio_pago") or "").upper(), gasto.get("medio_pago") or ""),
            "Sí" if (gasto.get("fijo_mensual") or gasto.get("origen_fijo_id")) else "No",
            comprobante.get("url") or "",
        ])
    escritor.writerow(["TOTAL", "", "", "", _pesos_csv(total - iva), _pesos_csv(iva), _pesos_csv(total), "", "", ""])
    return "\ufeff" + salida.getvalue()


def normalizar_categorias(nuevas: list[dict], actuales: list[dict], en_uso: set[str]) -> list[dict]:
    """Valida la lista editada. Mantiene los id existentes; una categoría en uso
    que se quitó vuelve como inactiva (no se pierde el nombre en el historial)."""
    resultado = []
    vistos_id = set()
    vistos_nombre = set()
    for item in nuevas:
        nombre = str((item or {}).get("nombre") or "").strip()[:60]
        if not nombre:
            continue
        clave_nombre = slug(nombre)
        if clave_nombre in vistos_nombre:
            raise ValueError(f"La categoría «{nombre}» está repetida.")
        identificador = str(item.get("id") or "").strip() or slug(nombre)
        base = identificador
        n = 2
        while identificador in vistos_id:
            identificador = f"{base}_{n}"
            n += 1
        vistos_id.add(identificador)
        vistos_nombre.add(clave_nombre)
        resultado.append({"id": identificador, "nombre": nombre, "activa": item.get("activa", True) is not False})
    if not any(c["activa"] for c in resultado):
        raise ValueError("Tiene que quedar al menos una categoría activa.")
    for categoria in actuales:
        if categoria["id"] in en_uso and categoria["id"] not in vistos_id:
            resultado.append({**categoria, "activa": False})
    return resultado
