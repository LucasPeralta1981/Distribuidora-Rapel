from pydantic import BaseModel, ConfigDict, Field


class ProveedorBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    empresa: str = Field(min_length=2, max_length=160)
    contacto: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=254)
    telefono: str = Field(default="", max_length=40)
    cuit: str = Field(default="", max_length=20)
    sitio_web: str = Field(default="", max_length=300)
    direccion: str = Field(default="", max_length=240)
    notas: str = Field(default="", max_length=2000)
    # Conector de sincronización (Etapa 2), ej.: "impotools". Vacío = manual.
    conector: str = Field(default="", max_length=40)


class CrearProveedor(ProveedorBase):
    pass


class ActualizarProveedor(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    empresa: str | None = Field(default=None, min_length=2, max_length=160)
    contacto: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    telefono: str | None = Field(default=None, max_length=40)
    cuit: str | None = Field(default=None, max_length=20)
    sitio_web: str | None = Field(default=None, max_length=300)
    direccion: str | None = Field(default=None, max_length=240)
    notas: str | None = Field(default=None, max_length=2000)
    conector: str | None = Field(default=None, max_length=40)
    activo: bool | None = None


