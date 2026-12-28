import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from routes.facturas import (
    router as facturas_router
)

from routes.cupones import (
    router as cupones_router
) 
from routes.webhook import (
    router as webhook_router
)

from routes.reportes import (
    router as reportes_router
)

from routes.admin import (
    router as admin_router
)

from routes.upload_imagen import (
    router as imagen_router
)

from routes.pagos import (
    router as pagos_router
)

from routes.importador_excel import (
    router as excel_router
)

from routes.carrito import (
    router as carrito_router
)

from routes.auth import (
    router as auth_router
)

from routes.productos import (
    router as productos_router
)

from routes.clientes import (
    router as clientes_router
)

from routes.categorias import (
    router as categorias_router
)

from routes.pedidos import (
    router as pedidos_router
)

from routes.proveedores import (
    router as proveedores_router
)
from routes.compras import (
    router as compras_router
)

from routes.envios import (
    router as envios_router
)

from routes.ofertas import (
    router as ofertas_router
)

from routes.configuracion import (
    router as configuracion_router
)

from routes.videos import (
    router as videos_router
)

from routes.cuenta import (
    router as cuenta_router
)

from routes.actividad import (
    router as actividad_router
)

app = FastAPI(
    title="Rapel Ecommerce API"
)

frontend_origin = os.getenv(
    "FRONTEND_PUBLIC_URL",
    "http://localhost:3000"
).rstrip("/")

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        f"{frontend_origin},http://localhost:3000,http://localhost:5173"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# ROUTERS
# ==========================================

app.include_router(
    facturas_router
)

app.include_router(
    webhook_router
)

app.include_router(
    cupones_router
)

app.include_router(
    reportes_router
)

app.include_router(
    admin_router
)

app.include_router(
    imagen_router
)

app.include_router(
    pagos_router
)

app.include_router(
    excel_router
)

app.include_router(
    carrito_router
)

app.include_router(
    auth_router
)

app.include_router(
    productos_router
)

app.include_router(
    clientes_router
)

app.include_router(
    categorias_router
)

app.include_router(
    pedidos_router
)

app.include_router(
    proveedores_router
)

app.include_router(
    compras_router
)

app.include_router(
    envios_router
)

app.include_router(
    ofertas_router
)

app.include_router(
    configuracion_router
)

app.include_router(
    videos_router
)

app.include_router(
    cuenta_router
)

app.include_router(
    actividad_router
)

# ==========================================
# ROOT
# ==========================================

@app.get("/")
def root():

    return {
        "mensaje":
        "API RAPEL funcionando"
    }
