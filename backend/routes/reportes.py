from fastapi import APIRouter, Depends

from database.mongodb import db

from datetime import datetime

from services.pago_service import (
    listar_pagos
)
from services.security_service import verificar_admin

router = APIRouter(
    prefix="/reportes",
    tags=["Reportes"],
    dependencies=[Depends(verificar_admin)]
)


# ==========================================
# DASHBOARD GENERAL
# ==========================================

@router.get("/dashboard")
def dashboard():

    pedidos = list(
        db.pedidos.find()
    )

    productos = list(
        db.productos.find()
    )

    clientes = list(
        db.clientes.find()
    )

    facturacion = 0

    for pedido in pedidos:

        if pedido.get(
            "estado_pago"
        ) == "APROBADO":

            facturacion += pedido.get(
                "total",
                0
            )

    return {

        "productos":
        len(productos),

        "clientes":
        len(clientes),

        "pedidos":
        len(pedidos),

        "facturacion":
        facturacion
    }


# ==========================================
# PRODUCTOS MAS VENDIDOS
# ==========================================

@router.get("/productos-mas-vendidos")
def productos_mas_vendidos():

    ventas = {}

    pedidos = list(
        db.pedidos.find(
            {
                "estado_pago":
                "APROBADO"
            }
        )
    )

    for pedido in pedidos:

        for item in pedido["items"]:

            codigo = item["codigo"]

            if codigo not in ventas:

                ventas[codigo] = {

                    "codigo":
                    codigo,

                    "nombre":
                    item["nombre"],

                    "cantidad_vendida":
                    0
                }

            ventas[codigo]["cantidad_vendida"] += item["cantidad"]

    resultado = sorted(

        ventas.values(),

        key=lambda x:
        x["cantidad_vendida"],

        reverse=True
    )

    return resultado


# ==========================================
# STOCK CRITICO
# ==========================================

@router.get("/stock-critico")
def stock_critico():

    productos = list(
        db.productos.find()
    )

    resultado = []

    for producto in productos:

        stock = producto.get(
            "stock",
            0
        )

        stock_minimo = producto.get(
            "stock_minimo",
            0
        )

        if stock <= stock_minimo:

            resultado.append({

                "codigo":
                producto["codigo"],

                "nombre":
                producto["nombre"],

                "stock":
                stock,

                "stock_minimo":
                stock_minimo
            })

    return resultado


# ==========================================
# REPORTE VENTAS
# ==========================================

@router.get("/ventas")
def ventas():

    total = 0

    pedidos = list(
        db.pedidos.find()
    )

    for pedido in pedidos:

        total += pedido.get(
            "total",
            0
        )

    return {

        "cantidad_pedidos":
        len(pedidos),

        "facturacion":
        total
    }


# ==========================================
# MEJORES CLIENTES
# ==========================================

@router.get("/mejores-clientes")
def mejores_clientes():

    clientes = {}

    pedidos = list(
        db.pedidos.find(
            {
                "estado_pago":
                "APROBADO"
            }
        )
    )

    for pedido in pedidos:

        email = pedido["cliente_email"]

        if email not in clientes:

            clientes[email] = {

                "cliente_email":
                email,

                "cantidad_pedidos":
                0,

                "total_comprado":
                0
            }

        clientes[email]["cantidad_pedidos"] += 1

        clientes[email]["total_comprado"] += pedido["total"]

    resultado = sorted(

        clientes.values(),

        key=lambda x:
        x["total_comprado"],

        reverse=True
    )

    return resultado


# ==========================================
# TICKET PROMEDIO
# ==========================================

@router.get("/ticket-promedio")
def ticket_promedio():

    pedidos = list(
        db.pedidos.find(
            {
                "estado_pago":
                "APROBADO"
            }
        )
    )

    if len(pedidos) == 0:

        return {
            "ticket_promedio": 0
        }

    total = 0

    for pedido in pedidos:

        total += pedido["total"]

    return {

        "ticket_promedio":
        round(
            total / len(pedidos),
            2
        )
    }
    
# ==========================================
# VENTAS POR MES
# ==========================================

@router.get("/ventas-por-mes")
def ventas_por_mes():

    resultado = {}

    pedidos = list(
        db.pedidos.find(
            {
                "estado_pago":
                "APROBADO"
            }
        )
    )

    for pedido in pedidos:

        fecha = pedido["fecha"]

        if isinstance(
            fecha,
            str
        ):

            fecha = datetime.fromisoformat(
                fecha
            )

        clave = fecha.strftime(
            "%Y-%m"
        )

        if clave not in resultado:

            resultado[clave] = 0

        resultado[clave] += pedido["total"]

    respuesta = []

    for mes, total in resultado.items():

        respuesta.append({

            "mes":
            mes,

            "facturacion":
            total
        })

    respuesta.sort(
        key=lambda x:
        x["mes"]
    )

    return respuesta


# ==========================================
# VENTAS POR DIA
# ==========================================

@router.get("/ventas-por-dia")
def ventas_por_dia():

    resultado = {}

    pedidos = list(
        db.pedidos.find(
            {
                "estado_pago":
                "APROBADO"
            }
        )
    )

    for pedido in pedidos:

        fecha = pedido["fecha"]

        if isinstance(
            fecha,
            str
        ):

            fecha = datetime.fromisoformat(
                fecha
            )

        clave = fecha.strftime(
            "%Y-%m-%d"
        )

        if clave not in resultado:

            resultado[clave] = 0

        resultado[clave] += pedido["total"]

    respuesta = []

    for fecha, total in resultado.items():

        respuesta.append({

            "fecha":
            fecha,

            "facturacion":
            total
        })

    respuesta.sort(
        key=lambda x:
        x["fecha"]
    )

    return respuesta


# ==========================================
# CATEGORIAS MAS VENDIDAS
# ==========================================

@router.get("/categorias-mas-vendidas")
def categorias_mas_vendidas():

    categorias = {}

    pedidos = list(
        db.pedidos.find(
            {
                "estado_pago":
                "APROBADO"
            }
        )
    )

    for pedido in pedidos:

        for item in pedido["items"]:

            producto = db.productos.find_one(
                {
                    "codigo":
                    item["codigo"]
                }
            )

            if not producto:

                continue

            categoria = producto.get(
                "categoria",
                "SIN CATEGORIA"
            )

            if categoria not in categorias:

                categorias[categoria] = 0

            categorias[categoria] += item["cantidad"]

    respuesta = []

    for categoria, cantidad in categorias.items():

        respuesta.append({

            "categoria":
            categoria,

            "cantidad":
            cantidad
        })

    respuesta.sort(

        key=lambda x:
        x["cantidad"],

        reverse=True
    )

    return respuesta


# ==========================================
# INVENTARIO
# ==========================================

@router.get("/inventario")
def inventario():

    productos = list(
        db.productos.find()
    )

    stock_total = 0

    stock_critico = 0

    sin_stock = 0

    valor_inventario = 0

    for producto in productos:

        stock = producto.get(
            "stock",
            0
        )

        precio = producto.get(
            "precio",
            0
        )

        stock_total += stock

        valor_inventario += (
            stock * precio
        )

        if stock == 0:

            sin_stock += 1

        if stock <= producto.get(
            "stock_minimo",
            0
        ):

            stock_critico += 1

    return {

        "productos":
        len(productos),

        "stock_total":
        stock_total,

        "stock_critico":
        stock_critico,

        "sin_stock":
        sin_stock,

        "valor_inventario":
        valor_inventario
    }

# ==========================================
# REPORTE PAGOS
# ==========================================

@router.get("/pagos")
def reporte_pagos():

    pagos = listar_pagos()

    aprobados = 0

    rechazados = 0

    pendientes = 0

    monto_aprobado = 0

    monto_rechazado = 0

    for pago in pagos:

        estado = pago.get(
            "estado",
            ""
        )

        monto = pago.get(
            "monto",
            0
        )

        if estado == "APROBADO":

            aprobados += 1

            monto_aprobado += monto

        elif estado == "RECHAZADO":

            rechazados += 1

            monto_rechazado += monto

        else:

            pendientes += 1

    return {

        "cantidad_pagos":
        len(pagos),

        "aprobados":
        aprobados,

        "rechazados":
        rechazados,

        "pendientes":
        pendientes,

        "monto_aprobado":
        monto_aprobado,

        "monto_rechazado":
        monto_rechazado
    }  
