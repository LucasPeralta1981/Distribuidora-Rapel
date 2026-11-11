# Integración en staging

Esta prueba queda separada de la suite unitaria. Requiere configuración explícita y se bloquea si la base no comienza con `rapel_test_` o el token de Mercado Pago no empieza con `TEST-`.

## Configuración requerida

Configura estas variables en el proceso que ejecuta la prueba, usando secretos de un entorno de pruebas:

- `RUN_STAGING_INTEGRATION=1`
- `STAGING_CONFIRMATION=I_CONFIRM_THIS_IS_STAGING`

Para ejecutarla localmente sin pegar secretos en el chat, copia `tests/staging/.env.staging.example` a `tests/staging/.env.staging` y completa el segundo archivo. `.env.staging` está excluido de Git y la suite lo carga antes de validar la configuración. Usa únicamente credenciales sandbox y bórralo cuando ya no lo necesites. También puedes inyectar las variables desde un gestor de secretos del entorno.
- `MONGO_TEST_URI`: URI de un clúster/base de pruebas con permisos limitados.
- `MONGO_TEST_DB_NAME`: nombre aislado, por ejemplo `rapel_test_staging`.
- `MERCADOPAGO_SANDBOX_ACCESS_TOKEN`: token de vendedor de prueba con prefijo `TEST-`.
- `MERCADOPAGO_WEBHOOK_SECRET`: secreto de Webhooks de esa aplicación sandbox.
- `BACKEND_PUBLIC_URL`: URL HTTPS pública del backend de staging.
- `FRONTEND_TEST_URL`: URL HTTPS del frontend de staging.

El backend desplegado y la prueba deben apuntar al mismo `MONGO_TEST_DB_NAME`, y el backend de staging debe tener las mismas credenciales sandbox y `BACKEND_PUBLIC_URL`. La prueba no lee `MONGO_URI` del `.env`: lo reemplaza por `MONGO_TEST_URI` después de validar toda la configuración.

## Frontend de staging

Antes de probar el checkout desde el navegador, configura `NEXT_PUBLIC_API_URL` en el entorno de build del frontend con la URL HTTPS del backend de staging y vuelve a desplegarlo. Las páginas del frontend usan esa variable para las llamadas a la API; la ruta proxy del webhook admite `BACKEND_INTERNAL_API_URL` como destino interno opcional. En el backend, permite el origen HTTPS del frontend mediante `FRONTEND_PUBLIC_URL` y, si corresponde, `CORS_ALLOWED_ORIGINS`.

## Ejecución

Desde `backend`, con las variables ya configuradas:

```powershell
Copy-Item .\tests\staging\.env.staging.example .\tests\staging\.env.staging
# Completa tests/staging/.env.staging localmente antes de ejecutar la prueba.
python -m unittest discover -s tests/staging -v
```

La prueba verifica que el backend público responda, hace ping a MongoDB, crea una preferencia real en Mercado Pago sandbox y procesa una notificación firmada contra la base de pruebas. El ID/URL de preferencia queda como artefacto sandbox; los documentos de pedido, pago y factura se limpian al terminar. El contador de facturas puede avanzar.

La notificación firmada de esta prueba simula la consulta del pago a Mercado Pago. Para confirmar la entrega real del webhook, hay que abrir un checkout de staging con un usuario comprador de prueba, completar una compra de prueba y verificar el pedido, pago y factura que genera el backend desplegado. Esa compra real de sandbox no se automatiza ni se inicia desde esta suite.

Para compras de prueba, Mercado Pago recomienda usar cuentas distintas para vendedor y comprador; su guía oficial detalla el flujo de Checkout Pro y tarjetas de prueba: [realizar compras de prueba](https://www.mercadopago.com.ar/developers/es/docs/checkout-pro-preferences/integration-test/test-purchases), [cuentas de prueba](https://www.mercadopago.com.ar/developers/es/docs/your-integrations/test/accounts).
