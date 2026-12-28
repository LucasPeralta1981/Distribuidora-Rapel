# Etapa 4 — Pagos y seguridad: qué cambió y cómo activarlo

Todo es compatible con lo anterior y queda **apagado o igual que antes** mientras
no se configure: sin variables de Mercado Pago el checkout ofrece solo efectivo;
transferencia, cuenta corriente, antifraude y verificación de email arrancan
apagados. Aceites y neumáticos siguen siendo **solo consulta** (además, el
backend ahora rechaza un pedido que los incluya).

## Panel → "Pagos y seguridad" (`/admin/pagos`)

| Sección | Qué hace |
|---|---|
| Medios de pago | Activar/desactivar Mercado Pago, transferencia, efectivo al retirar y cuenta corriente, con el texto que ve el cliente. Transferencia: alias, CBU/CVU, titular, CUIT y banco. |
| Antifraude | Puntaje de riesgo por pedido (cuenta nueva + monto alto, pagos rechazados, muchos pedidos seguidos, datos de facturación distintos, cliente moroso, DNI/CUIT de un cliente bloqueado). **Solo marca "Revisar"; nunca frena la compra.** Monto para pedir email verificado antes del primer pago online. |
| Pedidos para revisar | Aprobar o cancelar (con motivo; cancelar devuelve stock y saldo de cuenta corriente). También aparece una etiqueta "Revisar" en Pedidos. |
| Comprobantes | Ver el comprobante que subió el cliente, **Marcar pagado** (con motivo) o rechazarlo (el cliente puede subir otro). |
| Cuentas corrientes | Clientes mayoristas: habilitada, límite, saldo y disponible. Editar límite / ajustar saldo (pago recibido = negativo) con motivo. |
| Control interno | Acciones sensibles (quién, cuándo, antes → después y motivo) y "Revisar integridad": pedidos con importes cambiados por fuera del sistema y pedidos pagados sin registro de pago. |

## Reglas de control interno

- Marcar un pago (Pedidos → "Registrar pago y facturar", `/pagos/manual`, comprobantes) **exige motivo** y queda en Auditoría como acción sensible, con un registro en `pagos`.
- `PUT /pedidos/{id}/estado` ya no acepta PAGADO/APROBADO/CANCELADO: el pago y la cancelación tienen sus propias rutas.
- El total de un pedido solo cambia con `PATCH /seguridad/pedidos/{id}/total` (motivo obligatorio, no si está pagado). Cada pedido nuevo lleva un sello (HMAC) de sus importes; si alguien los cambia directo en la base, "Revisar integridad" lo muestra.
- Mercado Pago: el webhook verifica la firma `x-signature` (MP_WEBHOOK_SECRET), compara monto y moneda con el total, es idempotente (aprobado / pendiente / rechazado) y si llega un pago aprobado de un pedido cancelado lo registra y lo marca para revisar (no lo reactiva solo).
- El cliente no ve en su pedido el puntaje de riesgo, la revisión ni el sello.

## Cuenta corriente (mayoristas)

1. Activar "Cuenta corriente" en Medios de pago.
2. En la tabla de cuentas corrientes (aparecen los clientes MAYORISTA / B2B), Editar → habilitar y poner límite.
3. El cliente la ve en el checkout con su disponible. Un pedido suma al saldo; pagarlo o cancelarlo lo descuenta. Moroso/bloqueado no puede usarla.

## Variables (backend, Cloud Run → servicio → Editar y desplegar nueva revisión → Variables y secretos)

| Variable | Para qué |
|---|---|
| `MP_ACCESS_TOKEN` | Access token de Mercado Pago (Tus integraciones → Credenciales de producción). Sin él, Mercado Pago no aparece. |
| `MP_PUBLIC_KEY` | Public key (queda lista para Checkout Bricks; Checkout Pro no la necesita). |
| `MP_WEBHOOK_SECRET` | Clave secreta de Webhooks (Tus integraciones → Webhooks). Sin ella el webhook responde 503 y no se acreditan pagos solos. |
| `BACKEND_PUBLIC_URL`, `FRONTEND_PUBLIC_URL` | Ya existían: URL del webhook (`BACKEND_PUBLIC_URL/webhook/`) y back_urls (`/pago/resultado`). |
| `MP_MAX_CUOTAS` (12), `MP_EXCLUIR_TIPOS` (`ticket,atm`) | Opcionales. |
| `SELLO_PEDIDOS_SECRET` | Opcional; si falta se usa `JWT_SECRET`. No cambiarla después (los sellos viejos darían "alterado"). |
| `LIMITE_LOGIN_FALLIDOS` (8), `LIMITE_LOGIN_IP` (40), `LIMITE_CHECKOUT` (15) | Opcionales. |
| `SMTP_*` | Ya existían; la verificación de email solo funciona con SMTP configurado. |

Los nombres viejos `MERCADOPAGO_ACCESS_TOKEN` / `MERCADOPAGO_WEBHOOK_SECRET` siguen funcionando.
En Mercado Pago, configurar el webhook (evento "Pagos") a `https://<backend>/webhook/`.
No hay variables nuevas en el frontend (Netlify).

## Migración (opcional, idempotente, simulación por defecto)

```
python -m scripts.migracion_etapa4            # simulación
python -m scripts.migracion_etapa4 --aplicar  # crea índices
```

Solo crea índices; no cambia datos. Sin migrar, todo funciona igual.

## Colecciones y campos nuevos

Colecciones: `comprobantes` (archivos de transferencia, privados, máx. 5 MB), `email_verificaciones`.
Documentos en `configuracion`: `medios_pago`, `antifraude`.
Pedidos: `riesgo`, `revision`, `sello`, `comprobante`, `cuenta_corriente_cargada`, `ajuste_*`, `medio_pago_elegido`, `nota_pago`, `pago_registrado_por`.
Clientes: `cuenta_corriente_habilitada`, `email_verificado` (solo cuentas nuevas), `fecha_registro`.
Auditoría: `motivo`, `sensible`.
