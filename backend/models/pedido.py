from pydantic import BaseModel
from typing import List


class ItemPedido(BaseModel):

    codigo: str

    sku: str

    nombre: str

    cantidad: int

    precio_unitario: float

    subtotal: float


class Pedido(BaseModel):

    cliente_email: str

    items: List[ItemPedido]

    subtotal: float

    iva: float

    total: float

    medio_pago: str = "PENDIENTE"

    estado: str = "PENDIENTE"