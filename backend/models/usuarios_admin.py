import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class UsuarioAdministrado(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tipo: Literal["B2C", "B2B"] = "B2C"
    nombre: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=6, max_length=254)
    telefono: str = Field(min_length=6, max_length=40)
    password: str = Field(min_length=12, max_length=128)
    empresa: str = Field(default="", max_length=160)
    cuit: str = Field(default="", max_length=20)
    direccion: str = Field(default="", max_length=240)
    localidad: str = Field(default="", max_length=120)
    provincia: str = Field(default="", max_length=120)

    @field_validator("tipo", mode="before")
    @classmethod
    def normalizar_tipo(cls, value):
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def validar_email(cls, value):
        value = value.lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Ingresá un email válido.")
        return value

    @field_validator("cuit")
    @classmethod
    def normalizar_cuit(cls, value):
        digitos = re.sub(r"\D", "", value)
        if not digitos:
            return ""
        if len(digitos) != 11:
            raise ValueError("El CUIT debe tener 11 dígitos.")

        ponderadores = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
        suma = sum(int(digito) * peso for digito, peso in zip(digitos[:10], ponderadores))
        verificador = 11 - (suma % 11)
        if verificador == 11:
            verificador = 0
        elif verificador == 10:
            verificador = 9
        if int(digitos[-1]) != verificador:
            raise ValueError("El CUIT no es válido. Revisá los 11 dígitos.")
        return f"{digitos[:2]}-{digitos[2:10]}-{digitos[-1]}"

    @model_validator(mode="after")
    def validar_datos_b2b(self):
        if self.tipo == "B2B":
            if not self.empresa:
                raise ValueError("Para una cuenta B2B, la razón social es obligatoria.")
            if not self.cuit:
                raise ValueError("Para una cuenta B2B, el CUIT es obligatorio.")
            if not self.direccion:
                raise ValueError("Para una cuenta B2B, la dirección es obligatoria.")
        return self


class CrearAdministradorInicial(UsuarioAdministrado):
    token: str = Field(min_length=32, max_length=512)


class CambiarPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password_actual: str = Field(min_length=1, max_length=128)
    password_nueva: str = Field(min_length=12, max_length=128)
