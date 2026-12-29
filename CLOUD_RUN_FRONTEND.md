# Frontend en Google Cloud Run (servicio `rapel-web`)

Mismo proyecto y región que el backend (`project-e9092b6c-4d97-43bf-994`, `southamerica-east1`).
URL: https://rapel-web-322219123365.southamerica-east1.run.app

## Archivos
- `frontend/Dockerfile`: Next.js `output: "standalone"`, node 20 alpine, multi-stage, escucha en `$PORT` (8080).
- `frontend/.dockerignore`, `frontend/.gcloudignore`: no suben node_modules, .next ni .env.
- `frontend/cloudbuild.yaml`: opcional, para cambiar NEXT_PUBLIC_* sin editar el Dockerfile.

## Variables del navegador (se hornean en el build)
Valores por defecto en el Dockerfile (no son secretos):

| Variable | Valor |
|---|---|
| `NEXT_PUBLIC_API_URL` | https://rapel-api-322219123365.southamerica-east1.run.app |
| `NEXT_PUBLIC_RECUPERACION_PASSWORD` | `1` (hay SMTP) |
| `NEXT_PUBLIC_GOOGLE_CLIENT_ID` | vacío (botón de Google oculto) |
| `NEXT_PUBLIC_REGISTRO_ACTIVIDAD` | vacío (sección Actividad oculta) |
| `NEXT_PUBLIC_WHATSAPP_NUMBER` | vacío (el número sale de /configuracion/publica) |

`BACKEND_INTERNAL_API_URL` (proxy `/webhook`) es de servidor y opcional; si falta usa `NEXT_PUBLIC_API_URL`.

## Deploy (Cloud Shell, desde la carpeta frontend/)
    gcloud run deploy rapel-web --source . --region southamerica-east1 --allow-unauthenticated

Con otras NEXT_PUBLIC_* (ej. Client ID de Google):
    gcloud builds submit --config cloudbuild.yaml --substitutions=_GOOGLE_CLIENT_ID=xxxx.apps.googleusercontent.com
    gcloud run deploy rapel-web --image southamerica-east1-docker.pkg.dev/project-e9092b6c-4d97-43bf-994/cloud-run-source-deploy/rapel-web:latest --region southamerica-east1 --allow-unauthenticated

## Backend
`FRONTEND_PUBLIC_URL` (back_urls de Mercado Pago, enlaces de mails) = URL de rapel-web.
CORS: se permiten los orígenes de `CORS_ALLOWED_ORIGINS` (coma) y siempre `FRONTEND_PUBLIC_URL`.

## Nada de Netlify en el código
No hay redirects, funciones ni imágenes de Netlify; `/webhook` es una ruta de Next que corre igual en Cloud Run.
`netlify.toml` queda para cuando vuelva Netlify (el plugin @netlify/plugin-nextjs no está en package.json).
