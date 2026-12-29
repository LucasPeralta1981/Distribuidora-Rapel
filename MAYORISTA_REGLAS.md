# Precio mayorista por marca y rubro (clientes B2B)

Cuenta mayorista = cliente `tipo B2B` (lista_precio `MAYORISTA`). Para esas cuentas el precio de cada producto sale así, en este orden:

1. **Precio mayorista manual** del producto (`precio_mayorista`, editable en el producto o con `PATCH /productos/precio-mayorista/{codigo}`). Es una decisión explícita para ese artículo y gana sobre cualquier regla.
2. **Regla de marca + rubro**: la regla activa más específica que coincide. Una regla puede acotar la marca por rubro (`categoria`), subrubro (`tipo`) y/o palabras en el nombre (`contiene`, separadas por coma, alcanza con una, sin acentos ni mayúsculas). Más condiciones = más específica. A igual especificidad gana el menor descuento.
3. **Regla general de la marca** (sólo marca).
4. Si nada aplica: precio público.

**Piso de costo**: el resultado (regla o manual) nunca queda debajo del costo conocido (oferta de proveedor activa más barata con costo; si no hay, `precio_costo`). Si da menos, queda en el costo redondeado hacia arriba.

**Redondeo**: precio público × (1 − %/100), a peso entero (mitad hacia arriba). EMTOP 25 %: $11.538 → $8.654.

## Por qué se calcula al vuelo

El precio por regla no se guarda en el producto: se calcula en cada consulta (catálogo, carrito y pedido) desde el precio público vigente. Así:
- sobrevive a las actualizaciones de listas de proveedor (que reescriben `precio`) sin correr nada extra;
- cambiar o pausar una regla rige enseguida (caché de 30 s por instancia);
- no hay datos duplicados que se desincronicen.
El carrito y el pedido recalculan en el servidor, así que el cliente nunca impone el precio. Los descuentos especiales (Descuentos → por cliente/marca/rubro) se siguen aplicando encima en el checkout, como antes.

## Uso (Admin → Descuentos → «Precio mayorista (clientes B2B)»)

- Crear: marca, rubro/subrubro/palabras opcionales, % de descuento. La vista previa muestra a cuántos productos fija el precio, cuántos tienen precio manual (gana el manual), cuántos manda otra regla más específica y cuántos quedan topeados por costo.
- Editar / Pausar / Eliminar.
- «Usar regla»: borra el precio mayorista manual de los productos que toca esa regla para que pasen a usarla (pide confirmación, queda en Auditoría).

API (sólo admin): `GET/POST /reglas-mayorista/`, `PUT/DELETE /reglas-mayorista/{id}`, `POST /reglas-mayorista/vista-previa`, `POST /reglas-mayorista/{id}/quitar-precios-manuales` (`{"aplicar": true}` para aplicar; sin eso sólo cuenta). Colección Mongo: `reglas_mayorista` (se crea sola).

## EMTOP hoy

El 29/12/2026 se cargó a mano `precio_mayorista = round(precio × 0,75)` en los 441 productos EMTOP (backup en el workspace). Con estas reglas, para pasar a cálculo automático:
1. Crear la regla EMTOP 25 % (la vista previa va a decir «441 con precio mayorista manual»).
2. Botón «Usar regla» en esa regla → los precios quedan idénticos, pero desde ahí siguen a la lista.
3. Crear las reglas por rubro, ej. EMTOP + nombre contiene «batería, inalámbric» 15 %.
