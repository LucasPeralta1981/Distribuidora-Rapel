from pydantic import BaseModel


class Cliente(BaseModel):

    tipo: str = "B2C"

    rol: str = "CLIENTE"

    empresa: str = ""

    nombre: str

    email: str

    telefono: str

    password: str

    cuit: str = ""

    direccion: str = ""

    localidad: str = ""

    provincia: str = ""

    lista_precio: str = "MINORISTA"

    limite_credito: float = 0

    saldo_cta_cte: float = 0

    activo: bool = True

    # admin-hoy: "Tengo taller o comercio" en el registro. Queda como
    # solicitud; el admin la aprueba desde Clientes (el registro sigue B2C).
    solicita_mayorista: bool = False

    empresa_solicitada: str = ""

    cuit_solicitado: str = ""
    