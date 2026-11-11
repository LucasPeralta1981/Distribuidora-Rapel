from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services.security_service import verificar_admin


router = APIRouter(prefix="/envios", tags=["Envíos"])


class TarifaEnvio(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monto: float = Field(ge=0, le=100000000)
    activa: bool = True


@router.get("/tarifa")
def obtener_tarifa_envio():
    tarifa = db.envios.find_one({"_id": "tarifa_fija"})
    if not tarifa:
        return {"configurada": False, "activa": False, "monto": None}
    return {
        "configurada": True,
        "activa": bool(tarifa.get("activa")),
        "monto": float(tarifa.get("monto", 0)),
    }


@router.put("/tarifa", dependencies=[Depends(verificar_admin)])
def configurar_tarifa_envio(tarifa: TarifaEnvio):
    monto = round(tarifa.monto, 2)
    db.envios.update_one(
        {"_id": "tarifa_fija"},
        {
            "$set": {
                "monto": monto,
                "activa": tarifa.activa,
                "actualizado_en": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )
    return {"ok": True, "monto": monto, "activa": tarifa.activa}
