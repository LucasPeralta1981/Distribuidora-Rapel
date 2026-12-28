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

    # Precio al consumidor = precio_base × coeficiente (ver services/margen_service.py).
    # precio_base: precio de referencia (ej.: sugerido de Impotools + IVA).
    precio_base: float | None = Field(default=None, ge=0)

    # Coeficiente de rentabilidad: 1.0 = sin margen extra sobre la base.
    coeficiente: float = Field(default=1.0, ge=0.1, le=10)

    # Tipo o subrubro opcional (ej.: "Auto", "Camioneta", "Moto") para filtrar precios masivos.
    tipo: str = ""

    # Modelo del fabricante (opcional). Marca + modelo agrupa el mismo artículo
    # de distintos proveedores bajo un producto maestro (Etapa 2).
    modelo: str = ""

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
