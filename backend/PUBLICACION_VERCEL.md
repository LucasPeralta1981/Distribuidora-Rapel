# Publicación de RAPEL en Vercel

La aplicación puede publicarse desde el repositorio actual como dos proyectos: uno Next.js apuntando a `frontend` y otro FastAPI apuntando a `backend`. El backend exporta `app` desde `main.py`; Vercel detecta FastAPI con `requirements.txt`. El archivo `vercel.json` excluye el entorno local y las pruebas del paquete del servidor.

## Seguridad antes de publicar

- No conectes a Vercel un repositorio que contenga archivos `.env` con valores reales.
- No reutilices credenciales que hayan estado en un repositorio público: rótalas primero en el proveedor.
- Borrar `.env` de la última versión no lo elimina del historial de Git. La rotación invalida los valores expuestos; limpiar el historial es una tarea aparte.
- Las plantillas `backend/.env.example` y `frontend/.env.example` contienen nombres y valores de ejemplo solamente. Completa los archivos locales ignorados por Git.

## 1. Configurar el backend

Crear un proyecto Vercel con raíz `backend`. Antes de publicar, cargar estas variables en **Settings → Environment Variables** del proyecto de backend:

- `MONGO_URI`: URI de la base que se va a usar para el sitio. No usar una base con datos de clientes reales para las pruebas.
- `MONGO_DB_NAME`: nombre de la base dentro del clúster.
- `JWT_SECRET`: secreto largo y aleatorio para firmar sesiones.
- `FRONTEND_PUBLIC_URL`: URL HTTPS del proyecto frontend.
- `BACKEND_PUBLIC_URL`: URL HTTPS del proyecto backend.
- `CORS_ALLOWED_ORIGINS`: origen exacto del frontend, por ejemplo `https://tu-tienda.vercel.app`.
- `MERCADOPAGO_ACCESS_TOKEN`: token de sandbox para validar primero los pagos.
- `MERCADOPAGO_WEBHOOK_SECRET`: secreto de firma del webhook configurado en Mercado Pago.
- `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` y `CLOUDINARY_API_SECRET`: solo si se van a cargar imágenes.
- `ADMIN_BOOTSTRAP_TOKEN`: llave aleatoria de un solo uso, de al menos 32 caracteres.

La lista anterior también está en `backend/.env.example`. Para el frontend, configura `NEXT_PUBLIC_API_URL` según la URL HTTPS del backend; `frontend/.env.example` muestra el valor local de desarrollo.

No copiar valores secretos a Git ni al navegador. En Vercel, guardar los valores en el panel de variables; los cambios requieren una nueva implementación.

Una vez que la API responda, abrir `/` y `/docs`. Confirmar que el dominio de backend permita conexiones a MongoDB desde el despliegue.

## 2. Crear el primer administrador

Con `ADMIN_BOOTSTRAP_TOKEN` configurado, abrir la página `/login` del frontend, seleccionar **¿Es el primer ingreso del administrador?** e ingresar la misma llave junto con nombre, email, teléfono y una contraseña de al menos 12 caracteres. Luego de iniciar sesión, quitar `ADMIN_BOOTSTRAP_TOKEN` de las variables de Vercel y volver a implementar el backend. El alta inicial queda bloqueada después del primer administrador.

## 3. Configurar el frontend

Crear otro proyecto Vercel desde el mismo repositorio con raíz `frontend`. Vercel detectará Next.js. Configurar:

- `NEXT_PUBLIC_API_URL`: URL HTTPS pública del backend, sin barra final.

Guardar la variable y volver a implementar el frontend para que quede incluida en la compilación.

## 4. Dejar listo Mercado Pago sandbox

En el panel de Mercado Pago, configurar la URL de notificación como `BACKEND_PUBLIC_URL/webhook/` y usar el mismo secreto webhook en `MERCADOPAGO_WEBHOOK_SECRET`. Hacer el primer recorrido de compra con las credenciales de prueba. No cambiar a credenciales reales hasta verificar pedido, pago, webhook y factura.

## 5. Configurar entrega y catálogo

Desde administración, cargar proveedores, artículos y planillas de hasta 4 MB. Abrir los sitios de proveedores desde sus fichas y descargar su CSV/XLSX cuando esté disponible; revisar la vista previa antes de importar. La extracción automática de cualquier página de proveedor queda pendiente porque cada sitio tiene formatos y permisos distintos.

Configurar el precio de envío desde **Envíos**. Mientras no haya una tarifa activa, el checkout sólo ofrece retiro. La tarifa fija se consulta en el backend y se añade al pedido, al pago y al detalle PDF.

## Revisión antes de habilitar ventas

- Confirmar que login, registro, panel administrativo y catálogo carguen desde el dominio público.
- Confirmar que CORS permita el frontend y que no incluya dominios temporales.
- Confirmar creación de pedido, importe en Mercado Pago sandbox, notificación webhook y emisión de factura.
- Probar un pedido con retiro y otro con envío configurado.
- Revisar que las variables de producción usen credenciales de producción sólo después de completar las pruebas sandbox.
