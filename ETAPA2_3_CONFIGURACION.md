# Etapas 2 y 3 — qué cambió y cómo activarlo

Todo es **nuevo y al lado de lo existente**: productos, pedidos y clientes viejos
siguen funcionando igual. Las colecciones nuevas se crean solas al usarse.
Aceites y neumáticos siguen siendo **solo consulta** (sin precio ni carrito, y
sin descuentos).

## Panel (todo detrás del login de administrador)

| Sección | Qué hace |
|---|---|
| Proveedores | Alta/edición de proveedores, conector automático, **Sincronizar ahora**, registro de corridas, diferencias de precio pendientes y la opción "Actualizar precios automáticamente" (apagada por defecto). |
| Comparador | Ofertas por proveedor de cada producto (SKU, costo, precio, stock, disponibilidad, link), producto maestro (misma marca + modelo de distintos proveedores), equivalentes técnicos de otra marca y la opción más barata resaltada. |
| Seriales | Número de serie por unidad vendida (pedido + cliente + fecha) y búsqueda para garantía/fallas con estados: vendido, en garantía, falla reportada, reemplazado. También desde Pedidos → "Seriales". |
| Descuentos | Por cliente, marca o rubro (opcionalmente marca/rubro solo para un cliente), con vigencia. Se aplica el mejor descuento por artículo; los marcados "acumulables" se suman encima. El cliente lo ve en el checkout y en su pedido. |
| Gestión | Gastos (fijos, fletes, comisiones, impuestos, servicios, otros; recurrentes mensuales), rentabilidad por mes con cobertura de costo y proyección de 3 meses (tendencia o promedio, escenario %, por estado del cliente / provincia / tipo). |
| Clientes | Estados (activo, mayorista, VIP, moroso, inactivo, bloqueado). Inactivo/bloqueado no puede ingresar ni comprar y se conserva el historial. Borrado definitivo solo sin pedidos y escribiendo el email. |
| Auditoría | Quién cambió qué y cuándo (antes → después) en precios, productos, pedidos, clientes, descuentos/cupones, gastos, proveedores, ofertas y seriales. |
| Productos y precios | Nuevo campo "Modelo" y botón "Proveedores". Precios masivos: el backend acepta además `proveedor_id` (productos con oferta de ese proveedor). |
| Pedidos | Un solo botón **Factura** (antes "Factura PDF" + "Factura"). |

## Variables nuevas (backend, Cloud Run)

| Variable | Para qué |
|---|---|
| `IMPOTOOLS_USER`, `IMPOTOOLS_PASSWORD` | Activan el conector Impotools. Sin ellas el botón queda deshabilitado. |
| `IMPOTOOLS_LOGIN_URL`, `IMPOTOOLS_CAMPO_USUARIO`, `IMPOTOOLS_CAMPO_PASSWORD` | Opcionales: ajustar al formulario real de login cuando haya cuenta. |
| `IMPOTOOLS_URL_BUSQUEDA` | Opcional: búsqueda por SKU si la oferta no tiene link. |
| `IMPOTOOLS_DELAY_SEGUNDOS` (3), `IMPOTOOLS_MAX_POR_CORRIDA` (50) | Ritmo de la sincronización. |

No hay variables nuevas en el frontend.

## Migración (opcional, idempotente, simulación por defecto)

Desde `backend/` con `MONGO_URI` y `MONGO_DB_NAME` de la base a migrar:

```
python -m scripts.migracion_etapa2_3                      # simulación: solo informa
python -m scripts.migracion_etapa2_3 --aplicar            # índices + estado_cliente
python -m scripts.migracion_etapa2_3 --aplicar --ofertas-iniciales [--crear-proveedores]
```

Hacé un backup (Atlas → snapshot o `mongodump`) antes de `--aplicar`.
Sin migrar todo funciona igual; la migración agrega índices (rendimiento y
serie única por producto) y, si se pide, una oferta inicial por producto que ya
tenga el texto `proveedor` cargado. No cambia precios.

## Sincronización por cron (opcional)

`python -m scripts.sincronizar_proveedores --conector impotools` (no hace nada sin credenciales).
El botón "Sincronizar ahora" corre en segundo plano dentro del servidor: en Cloud
Run conviene CPU "siempre asignada" o usar el cron/Cloud Scheduler con este script.

## Colecciones nuevas

`ofertas_proveedor`, `seriales`, `sincronizaciones`, `gastos`, `descuentos`, `auditoria`.
Campos nuevos opcionales: `productos.modelo`, `productos.maestro_codigo`,
`productos.equivalentes`, `proveedores.conector`, `clientes.estado_cliente`,
`clientes.nota_estado`, y en pedidos nuevos con descuento especial:
`descuento_especial`, `descuento_cupon`, `descuentos_aplicados` (el campo
`descuento` pasa a ser cupón + especial).
