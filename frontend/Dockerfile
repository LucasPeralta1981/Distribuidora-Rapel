# Imagen del frontend (Next.js) para Google Cloud Run. Cloud Run define $PORT.
#
# Las NEXT_PUBLIC_* se hornean en el build (Next las reemplaza en el JS del
# navegador), así que van como ARG. Los valores por defecto son los de
# producción y no son secretos, para que alcance con:
#   gcloud run deploy rapel-web --source . --region southamerica-east1 --allow-unauthenticated
# Para cambiar alguno sin tocar este archivo, usar cloudbuild.yaml (ver allí).

# ---- 1) Dependencias ----
FROM node:20-alpine AS deps
RUN apk add --no-cache libc6-compat
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# ---- 2) Build ----
FROM node:20-alpine AS builder
WORKDIR /app
ARG NEXT_PUBLIC_API_URL=https://rapel-api-322219123365.southamerica-east1.run.app
ARG NEXT_PUBLIC_RECUPERACION_PASSWORD=1
ARG NEXT_PUBLIC_GOOGLE_CLIENT_ID=322219123365-i9bb8olp2c6n66hrlf14a2pfpaijqugg.apps.googleusercontent.com
ARG NEXT_PUBLIC_REGISTRO_ACTIVIDAD=
ARG NEXT_PUBLIC_WHATSAPP_NUMBER=
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL \
    NEXT_PUBLIC_RECUPERACION_PASSWORD=$NEXT_PUBLIC_RECUPERACION_PASSWORD \
    NEXT_PUBLIC_GOOGLE_CLIENT_ID=$NEXT_PUBLIC_GOOGLE_CLIENT_ID \
    NEXT_PUBLIC_REGISTRO_ACTIVIDAD=$NEXT_PUBLIC_REGISTRO_ACTIVIDAD \
    NEXT_PUBLIC_WHATSAPP_NUMBER=$NEXT_PUBLIC_WHATSAPP_NUMBER \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# ---- 3) Ejecución (solo el servidor standalone) ----
FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=8080 \
    HOSTNAME=0.0.0.0
RUN addgroup -S -g 1001 nodejs && adduser -S -u 1001 -G nodejs nextjs
COPY --from=builder --chown=nextjs:nodejs /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
USER nextjs
EXPOSE 8080
CMD ["node", "server.js"]
