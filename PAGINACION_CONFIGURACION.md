# Catálogo paginado (rama `mejoras-paginacion`)

Objetivo: que la tienda y el panel funcionen con ~25.000 artículos sin bajar el
catálogo completo en cada visita (antes: 0,9 MB; con la lista de Icepar, ~18-20 MB).

## Backend

- `GET /productos/listado` (público): `pagina`, `limite` (24 por defecto, máx. 100),
  `buscar`, `categoria`, `subcategoria` (campo `tipo`, ej. rubro de Icepar), `marca`,
  `proveedor`, `destacado`, `oferta` (`precio_oferta > 0`), `a_pedido`, `disponible`,
  `precio_min`, `precio_max`, `orden` (`relevancia`, `precio-asc`, `precio-desc`,
  `nombre`, `nombre-desc`, `nuevos`, `codigo`), `facetas` (true/false).
  Devuelve `items`, `total`, `pagina`, `limite`, `paginas`, `hay_mas`, `orden` y
  `facetas` (`categorias`, `marcas`, `subcategorias` con su cantidad).
  - Búsqueda: cada palabra en código, SKU, nombre, marca, modelo o descripción, sin
    mayúsculas ni acentos.
  - Solo consulta (aceites, neumáticos): sin precio en la respuesta como antes; el
    filtro de precio los excluye y el orden por precio los deja al final.
  - "EMTOP" incluye los artículos de Impotools sin marca con código E+letra (igual
    que la tienda).
- `GET /productos/admin/listado` (admin): lo mismo + `estado`
  (`activos`/`inactivos`/`todos`), `venta` (`habilitada`/`consulta`), `sin_sku`;
  trae base, coeficiente y descripción; suma `total_catalogo`, `sin_sku` y la faceta
  `proveedores`.
- `GET /productos/admin/opciones` (admin): rubros, marcas, proveedores y tipos de los
  productos activos (para los selectores del panel).
- `GET /productos/destacados?limite=N` (opcional; sin `limite` responde como antes).
- `GET /productos/` sin paginar **se mantiene** por compatibilidad (el frontend ya no
  lo usa, salvo como respaldo si el backend publicado todavía no tiene `/listado`).
- Compresión GZip para respuestas de más de 1 KB.

## Índices (no se crean solos)

```
cd backend
python -m scripts.migracion_paginacion            # simulación
python -m scripts.migracion_paginacion --aplicar  # crea los índices
```

Idempotente; no cambia datos; si ya existe un índice con las mismas claves (aunque
con otro nombre) lo deja.

## Frontend

- `/productos`: filtros en la URL (enlace para compartir), búsqueda al servidor con
  espera de 400 ms, primera página de 24 y scroll infinito (con botón "Mostrar más").
- Inicio: pide sólo 12 destacados.
- Panel: "Productos y precios" paginado (50 por página) con búsqueda, rubro, marca,
  proveedor, estado (incluye inactivos, p. ej. Icepar) y venta; comparador y
  presupuestos buscan en el servidor; descuentos y precios masivos usan
  `/productos/admin/opciones`; el tablero muestra los últimos 20.
