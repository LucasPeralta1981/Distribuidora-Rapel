from pydantic import BaseModel, Field

class Producto(BaseModel):

    codigo: str

    sku: str

    nombre: str

    marca: str = ""

    proveedor: str = ""

    categoria: str

    descripcion: str

    precio: float = Field(ge=0)

    precio_mayorista: float | None = Field(default=None, ge=0)

    precio_lista: float = Field(default=0, ge=0)

    precio_oferta: float = Field(default=0, ge=0)

    stock: int = Field(ge=0)

    stock_minimo: int = Field(default=0, ge=0)

    imagen: str = ""

    destacado: bool = False

    activo: bool = True

    # Venta a pedido: se puede vender sin límite de stock.
    a_pedido: bool = False

    # Si es False el producto es sólo de consulta: sin precio público ni carrito.
    venta_habilitada: bool = True

    unidad_medida: str = "UN"

    peso: float = Field(default=0, ge=0)

    iva: float = Field(default=21, ge=0, le=100)

    venta_minima: int = Field(default=1, gt=0)

    slug: str = ""
