from pydantic import BaseModel, Field


class ItemCarrito(BaseModel):

    codigo_producto: str

    cantidad: int = Field(gt=0)


class AgregarCarrito(BaseModel):

    cliente_email: str

    codigo_producto: str

    cantidad: int = Field(gt=0)
    
