from pydantic import BaseModel


class DashboardResponse(BaseModel):

    productos: int

    clientes: int

    pedidos: int

    facturacion: float

    pedidos_pendientes: int

    pedidos_pagados: int

    stock_critico: int
    