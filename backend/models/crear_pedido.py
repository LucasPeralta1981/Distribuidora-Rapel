from typing import Literal

from pydantic import BaseModel, Field

class CrearPedido(BaseModel):

    cliente_email: str

    medio_pago: str = "MERCADOPAGO"

    cupon: str | None = None

    nombre_facturacion: str | None = None

    dni_cuit: str | None = None

    direccion_facturacion: str | None = None

    tipo_entrega: Literal["RETIRO", "ENVIO"] = "RETIRO"

    direccion_envio: str | None = Field(default=None, max_length=300)
