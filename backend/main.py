import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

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

# Etapa 2 y 3
from routes.catalogo_proveedores import router as catalogo_proveedores_router
from routes.seriales import router as seriales_router
from routes.sincronizacion import router as sincronizacion_router
from routes.gestion import router as gestion_router, router_gastos as gastos_router
from routes.cuenta_corriente import router as cuenta_corriente_router
from routes.gastos_empresa import router as gastos_empresa_router
from routes.descuentos import router as descuentos_router
from routes.reglas_mayorista import router as reglas_mayorista_router
from routes.auditoria import router as auditoria_router
from routes.logistica import router as logistica_router
from services.auditoria_middleware import AuditoriaMiddleware
# Etapa 4
from routes.seguridad import router_tienda as seguridad_tienda_router, router_admin as seguridad_admin_router

app = FastAPI(
    title="Rapel Ecommerce API"
)

frontend_origin = os.getenv(
    "FRONTEND_PUBLIC_URL",
    "http://localhost:3000"
).rstrip("/")

# Orígenes permitidos: los de CORS_ALLOWED_ORIGINS (separados por coma) o, si
# no está, los locales; FRONTEND_PUBLIC_URL siempre se suma. Así el sitio en
# Cloud Run (rapel-web) y el de Netlify pueden convivir durante la mudanza.
cors_origins = []
for origin in [frontend_origin] + os.getenv(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:3000,http://localhost:5173"
).split(","):
    origin = origin.strip().rstrip("/")
    if origin and origin not in cors_origins:
        cors_origins.append(origin)

# Auditoría de cambios de administración (va por dentro de CORS).
app.add_middleware(AuditoriaMiddleware)


# admin-hoy: las respuestas autenticadas (panel, cuenta del cliente) no se
# guardan en ninguna caché (navegador ni intermediarios). Evita listas viejas
# después de crear algo, como la de reglas mayoristas en /admin/descuentos.
@app.middleware("http")
async def sin_cache_si_autenticado(request, call_next):
    respuesta = await call_next(request)
    if request.headers.get("authorization") and "cache-control" not in respuesta.headers:
        respuesta.headers["Cache-Control"] = "no-store"
    return respuesta

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Comprime las respuestas grandes (listados JSON) si el navegador lo acepta.
app.add_middleware(GZipMiddleware, minimum_size=1000)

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

for router_etapa in (
    catalogo_proveedores_router,
    seriales_router,
    sincronizacion_router,
    gastos_router,
    gestion_router,
    descuentos_router,
    reglas_mayorista_router,
    auditoria_router,
    logistica_router,
    seguridad_tienda_router,
    seguridad_admin_router,
):
    app.include_router(router_etapa)

app.include_router(cuenta_corriente_router)
app.include_router(gastos_empresa_router)


# ==========================================
# ROOT
# ==========================================

@app.get("/")
def root():

    return {
        "mensaje":
        "API RAPEL funcionando"
    }
