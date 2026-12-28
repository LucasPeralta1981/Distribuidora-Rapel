"""Auditoría interna: quién cambió qué, cuándo, y cómo estaba antes/después.

Nunca interrumpe la operación auditada: si el registro falla, la operación
sigue igual (se pierde sólo la línea de auditoría).
"""

from datetime import date, datetime, timezone

from bson import ObjectId


ENTIDADES = {
    "producto", "precio", "pedido", "cliente", "descuento", "gasto",
    "proveedor", "oferta_proveedor", "serial", "sincronizacion",
    # Etapa 4
    "pago", "medios_pago", "antifraude", "cuenta_corriente",
}

CAMPOS_PRIVADOS = {"password", "password_hash", "token", "token_hash", "google_sub"}
LIMITE_LISTA = 50


def _limpio(valor, profundidad=0):
    if profundidad > 6:
        return str(valor)[:200]
    if isinstance(valor, dict):
        return {
            str(k): _limpio(v, profundidad + 1)
            for k, v in valor.items()
            if str(k) not in CAMPOS_PRIVADOS
        }
    if isinstance(valor, (list, tuple)):
        return [_limpio(v, profundidad + 1) for v in list(valor)[:LIMITE_LISTA]]
    if isinstance(valor, ObjectId):
        return str(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return str(valor)[:200]


def diferencias(antes: dict | None, despues: dict | None):
    """Devuelve (antes, despues) reducidos a las claves que cambiaron."""
    antes = _limpio(antes) if isinstance(antes, dict) else None
    despues = _limpio(despues) if isinstance(despues, dict) else None
    if antes is None or despues is None:
        return antes, despues
    claves = set(antes) | set(despues)
    cambiadas = sorted(k for k in claves if k != "_id" and antes.get(k) != despues.get(k))
    return ({k: antes.get(k) for k in cambiadas}, {k: despues.get(k) for k in cambiadas})


def _usuario(usuario) -> str:
    if isinstance(usuario, dict):
        return str(usuario.get("email") or "desconocido")
    if isinstance(usuario, str):
        return usuario
    return "desconocido"


def registrar(database, usuario, entidad: str, accion: str, referencia="",
              antes=None, despues=None, extra=None, motivo: str | None = None,
              sensible: bool = False) -> bool:
    """Guarda una línea en la colección ``auditoria``. Devuelve True si se guardó."""
    try:
        coleccion = getattr(database, "auditoria", None)
        if coleccion is None:
            return False
        a, d = diferencias(antes, despues)
        documento = {
            "fecha": datetime.now(timezone.utc),
            "usuario": _usuario(usuario),
            "entidad": entidad,
            "accion": accion,
            "referencia": str(referencia or ""),
            "antes": a,
            "despues": d,
        }
        if extra:
            documento["extra"] = _limpio(extra)
        if motivo:
            documento["motivo"] = str(motivo)[:500]
        if sensible:
            # Etapa 4: acciones sensibles (pagos, importes, revisión antifraude).
            documento["sensible"] = True
        coleccion.insert_one(documento)
        return True
    except Exception:
        return False


def leer(coleccion, filtro):
    """find_one tolerante: devuelve un dict o None (nunca rompe la operación)."""
    try:
        documento = coleccion.find_one(filtro)
        return dict(documento) if isinstance(documento, dict) else None
    except Exception:
        return None
