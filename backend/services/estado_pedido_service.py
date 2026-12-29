"""Cambios de estado logístico de un pedido (preparar, despachar, entregar).

Reglas (QA admin 29/12/2026):
- Pedido inexistente -> 404; id inválido -> 400 (antes daba 200 "ok" o 500).
- Un pedido CANCELADO o RECHAZADO no se puede preparar, despachar ni entregar
  (antes se podía "revivir" un cancelado al que ya se le había devuelto el stock).
- Los botones del panel no vuelven atrás (ej. de ENTREGADO a PREPARANDO).
  La ruta genérica ``/pedidos/{id}/estado`` sí permite corregir hacia atrás.
- Cada cambio queda en Auditoría y guarda la fecha del paso (fecha_preparando,
  fecha_despachado, fecha_entregado).
"""

from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException

from services import auditoria_service

ORDEN_LOGISTICO = {
    "PENDIENTE": 0,
    "PAGADO": 0,
    "PREPARANDO": 1,
    "DESPACHADO": 2,
    "ENTREGADO": 3,
}
ESTADOS_CERRADOS = {"CANCELADO", "RECHAZADO"}

_TEXTO = {
    "PENDIENTE": "pendiente",
    "PAGADO": "pagado",
    "PREPARANDO": "en preparación",
    "DESPACHADO": "despachado",
    "ENTREGADO": "entregado",
    "CANCELADO": "cancelado",
    "RECHAZADO": "rechazado",
}


def _texto(estado: str) -> str:
    return _TEXTO.get(estado, estado.lower())


def mover_estado(database, pedido_id, nuevo: str, usuario=None, permitir_retroceso: bool = False) -> dict:
    nuevo = str(nuevo or "").strip().upper()
    try:
        object_id = ObjectId(str(pedido_id))
    except Exception:
        raise HTTPException(status_code=400, detail="Pedido inválido")

    pedido = database.pedidos.find_one({"_id": object_id})
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    actual = str(pedido.get("estado") or "PENDIENTE").strip().upper()
    if actual == nuevo:
        return {"ok": True, "estado": nuevo}

    if actual in ESTADOS_CERRADOS:
        raise HTTPException(
            status_code=409,
            detail=f"El pedido está {_texto(actual)}: no se puede pasar a {_texto(nuevo)}.",
        )

    if (
        not permitir_retroceso
        and actual in ORDEN_LOGISTICO
        and nuevo in ORDEN_LOGISTICO
        and ORDEN_LOGISTICO[nuevo] < ORDEN_LOGISTICO[actual]
    ):
        raise HTTPException(
            status_code=409,
            detail=f"El pedido ya está {_texto(actual)}: no puede volver a {_texto(nuevo)}.",
        )

    # Cualquier acción del admin sobre el pedido lo saca de "Nuevos" (bandeja Hoy).
    cambios = {"estado": nuevo, "visto_admin": True}
    if nuevo in ("PREPARANDO", "DESPACHADO", "ENTREGADO"):
        cambios[f"fecha_{nuevo.lower()}"] = datetime.now(timezone.utc)

    resultado = database.pedidos.update_one({"_id": object_id, "estado": pedido.get("estado")}, {"$set": cambios})
    if resultado.matched_count == 0:
        raise HTTPException(
            status_code=409,
            detail="El pedido cambió mientras tanto. Recargá la lista y probá de nuevo.",
        )

    if not isinstance(usuario, dict):
        usuario = {}
    try:
        auditoria_service.registrar(
            database, usuario, "pedido", "estado", str(pedido_id),
            {"estado": actual}, {"estado": nuevo},
        )
    except Exception:
        pass

    return {"ok": True, "estado": nuevo}
