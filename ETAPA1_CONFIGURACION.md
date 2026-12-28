# Etapa 1 — qué cambió y cómo activarlo

Todo lo nuevo queda **apagado u oculto** mientras falte su variable, así que
mergear esta rama no cambia la tienda publicada salvo la corrección del IVA.

| Función | Backend (Cloud Run `rapel-api`) | Frontend (Netlify) |
|---|---|---|
| IVA incluido (corrección) | — (siempre activo) | — |
| Continuar con Google | `GOOGLE_CLIENT_ID` | `NEXT_PUBLIC_GOOGLE_CLIENT_ID` (mismo valor) |
| Olvidé mi contraseña | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` (+ `FRONTEND_PUBLIC_URL` ya existente para armar el enlace) | `NEXT_PUBLIC_RECUPERACION_PASSWORD=1` |
| Factura (formato presupuesto, no fiscal) | — | — (Pedidos → botón "Factura") |
| Registro de actividad | `REGISTRO_ACTIVIDAD=1` | `NEXT_PUBLIC_REGISTRO_ACTIVIDAD=1` |

Google: en Google Cloud Console → APIs y servicios → Credenciales → ID de cliente
OAuth "Aplicación web", con orígenes autorizados `https://distribuidora-rapel.netlify.app`
(y `http://localhost:3000` para pruebas). No hace falta URI de redirección (popup).

Nuevas rutas del backend: `POST /auth/google`, `GET /auth/google/estado`,
`POST /auth/olvide-password`, `POST /auth/restablecer-password`,
`POST /facturas/comprobante/{pedido_id}` (admin), `POST /actividad`,
`GET /actividad/resumen?dias=30` (admin).

Colecciones nuevas en Mongo (se crean solas): `password_resets`, `actividad`.
Índices recomendados (opcional): `password_resets.token_hash`,
`actividad.fecha` (con TTL si se quiere borrar eventos viejos).
