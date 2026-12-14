from pydantic import BaseModel


class ItemCarrito(BaseModel):

    cliente_email: str

    codigo_producto: str

    cantidad: int