from pydantic import BaseModel

from datetime import datetime


class Cupon(BaseModel):

    codigo: str

    tipo: str

    valor: float

    activo: bool = True

    fecha_inicio: datetime

    fecha_fin: datetime

    usos_maximos: int = 0

    usos_actuales: int = 0