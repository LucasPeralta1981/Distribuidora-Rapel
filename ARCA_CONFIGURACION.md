# Factura electrónica ARCA (ex AFIP) con CAE

Desde un pedido **pagado**, el panel emite la factura electrónica: pide el CAE a
ARCA (WSAA + WSFEv1), guarda CAE, vencimiento y número, y genera el PDF con el QR
de ARCA. Sin certificado configurado **todo queda apagado**: el panel de pedidos
muestra "Falta configurar ARCA" y el botón aparece deshabilitado.

## Qué hace

- **Letra automática**: si el emisor es Responsable Inscripto → **A** a clientes RI
  o monotributistas (exige CUIT) y **B** al resto (consumidor final, exento). Si es
  Monotributo o Exento → siempre **C**.
- **Importes**: los precios ya incluyen IVA. En A/B se discrimina IVA 21 %
  (neto = total / 1,21); en C no. Neto + IVA = total exacto. Se informa la
  condición IVA del receptor (`CondicionIVAReceptorId`, obligatoria desde 2025).
- **Numeración**: consulta `FECompUltimoAutorizado` y pide el siguiente. Si otro
  comprobante tomó ese número (error 10016) reintenta solo.
- **Sin duplicados**: un pedido con CAE devuelve siempre la misma factura. Si ARCA no
  responde al pedir el CAE (corte, timeout), el pedido queda en "Verificar factura
  ARCA" y el próximo intento primero consulta (`FECompConsultar`) si ese número
  quedó autorizado antes de pedir otro. Bloqueo para no emitir dos veces a la vez.
- **Ticket de acceso (WSAA)** guardado en la colección `arca_tickets` y reutilizado
  hasta 10 minutos antes de vencer (ARCA no da otro mientras haya uno vigente).
- **PDF** (`GET /facturas/pdf/{pedido}`, admin y cliente): hoja A4 completa con el
  logo de R.A.P.E.L (incluido en `backend/assets/rapel-logo.png`, no depende de
  internet), encabezado con emisor y recuadro de letra y código, bloque del cliente,
  tabla que se estira hasta el pie y, abajo de todo, totales, leyendas, QR y CAE.
  Con muchos renglones pagina repitiendo encabezado y títulos ("Página x de y"). Letra y código,
  emisor, receptor, detalle (en A sin IVA), totales, leyenda de Transparencia Fiscal
  (Ley 27.743) en B, CAE, vencimiento y **QR de ARCA**. En homologación lleva la
  marca "comprobante de prueba sin validez fiscal".
- **Auditoría**: cada emisión queda como acción sensible (quién, letra, número, CAE).
- El comprobante interno (sin CAE) usa el mismo diseño, con letra "X" y la leyenda
  "Comprobante no válido como factura"; sus datos no cambiaron.

### Rutas (admin)

| Ruta | Para qué |
|---|---|
| `GET /facturas/arca/estado` | Configurado o "Falta configurar ARCA", qué falta, ambiente, punto de venta, vencimiento del certificado. Nunca devuelve el certificado ni la clave. |
| `GET /facturas/arca/pedido/{id}` | Datos sugeridos del cliente, letra e importes. |
| `POST /facturas/arca/emitir/{id}` | Emite. Body: `condicion_iva_receptor`, `doc_tipo` (CUIT/CUIL/DNI/SIN_IDENTIFICAR), `doc_nro`, `nombre`, `domicilio`. 503 sin configurar, 409 si no está pagado, 422 si ARCA rechaza (con el motivo), 504 si ARCA no responde. |

## Variables de entorno (Cloud Run)

| Variable | Valor |
|---|---|
| `ARCA_CUIT` | CUIT del emisor (con o sin guiones). |
| `ARCA_CERT` | Certificado `.crt` de ARCA: contenido PEM, ruta a archivo o base64. |
| `ARCA_KEY` | Clave privada `.key`: contenido PEM, ruta o base64. **Secreta.** |
| `ARCA_KEY_PASSWORD` | Opcional, si la clave tiene contraseña. |
| `ARCA_PTO_VTA` | Número del punto de venta web service (p. ej. `3`). |
| `ARCA_CONDICION_IVA` | `RESPONSABLE_INSCRIPTO`, `MONOTRIBUTO` o `EXENTO`. |
| `ARCA_PRODUCCION` | `true` para facturas reales; sin valor = **homologación** (pruebas). |
| `ARCA_RAZON_SOCIAL`, `ARCA_NOMBRE_FANTASIA`, `ARCA_DOMICILIO`, `ARCA_IIBB`, `ARCA_INICIO_ACTIVIDADES` | Datos del emisor para el PDF (obligatorios en una factura real, salvo el nombre de fantasía). |

Ejemplo con los datos de la constancia de ARCA de R.A.P.E.L:

```
ARCA_CUIT=20-28759895-6
ARCA_CONDICION_IVA=RESPONSABLE_INSCRIPTO
ARCA_RAZON_SOCIAL=PERALTA LUCAS EMILIANO
ARCA_NOMBRE_FANTASIA=R.A.P.E.L
ARCA_DOMICILIO=Pje. Salceda 626, Tandil (7000), Buenos Aires
ARCA_IIBB=            # falta el dato: sin valor el PDF muestra "-"
ARCA_INICIO_ACTIVIDADES=04/2026
```

Recomendado en Cloud Run: guardar cert y clave en **Secret Manager** y montarlos
como archivos (`ARCA_CERT=/secrets/arca/rapel.crt`, `ARCA_KEY=/secrets/arca-key/rapel.key`).

## Pasos en ARCA (con Clave Fiscal nivel 3)

Homologación y producción son certificados distintos: primero probar en homologación.

1. **Generar la clave y el pedido de certificado** (en la PC, con OpenSSL):
   ```
   openssl genrsa -out rapel.key 2048
   openssl req -new -key rapel.key -subj "/C=AR/O=RAPEL/CN=rapel/serialNumber=CUIT 20XXXXXXXXX" -out rapel.csr
   ```
   Guardar `rapel.key` en un lugar seguro: no se sube a GitHub ni se manda por mail.
2. **Homologación**: en ARCA adherir el servicio **"WSASS - Autogestión
   Certificados Homologación"**. Ahí: *Nuevo certificado* → nombre `rapel` → pegar
   el contenido de `rapel.csr` → copiar el certificado y guardarlo como `rapel.crt`.
   Luego *Crear autorización a servicio*: elegir ese certificado y el servicio
   **wsfe - Facturación Electrónica**.
3. Cargar en Cloud Run `ARCA_CUIT`, `ARCA_CERT`, `ARCA_KEY`, `ARCA_PTO_VTA` (en
   homologación cualquier número, p. ej. `1`), `ARCA_CONDICION_IVA`, sin
   `ARCA_PRODUCCION`. Emitir una factura de prueba desde un pedido pagado y revisar el PDF.
4. **Producción**: en ARCA → **Administración de Certificados Digitales** →
   *Agregar alias* `rapel` → subir un `.csr` (puede ser el mismo u otro con
   otra clave) → descargar el `.crt` de producción.
5. **Administrador de Relaciones de Clave Fiscal** → *Nueva relación* → Representado:
   el CUIT → Servicio: **ARCA → WebServices → Facturación Electrónica** →
   Representante: el certificado (alias `rapel`) → confirmar.
6. **Punto de venta**: *Administración de puntos de venta y domicilios* → *Agregar*
   → sistema **"Factura Electrónica - Monotributo - Web Services"** (monotributo) o
   **"RECE para aplicativo y web services"** (responsable inscripto). Usar ese
   número en `ARCA_PTO_VTA` (no sirve el punto de venta de "Comprobantes en línea").
7. En Cloud Run: cert y clave de producción, `ARCA_PTO_VTA` real,
   `ARCA_PRODUCCION=true` y los datos del emisor para el PDF. Nuevo deploy.

## Límites de esta versión

- IVA por alícuota (A y B): cada renglón usa la alícuota de su producto. Se toma
  del renglón del pedido (los pedidos nuevos guardan `iva` en cada renglón, también
  los de ofertas/combos); si el pedido es anterior y no la guarda, del producto por
  código (aunque esté dado de baja); si tampoco hay dato, 21 %. Alícuotas soportadas:
  0 % (Id 3), 2,5 % (Id 9), 5 % (Id 8), 10,5 % (Id 4), 21 % (Id 5) y 27 % (Id 6);
  otro valor frena la emisión con un aviso que nombra el producto.
- Cálculo: el total del pedido es el que se factura. Los importes de los renglones
  (subtotal menos descuento especial del renglón) se ajustan al total menos el envío
  prorrateando en centavos (mayor resto), así el cupón, los descuentos generales y
  un ajuste manual del total se reparten entre los productos según su peso. Por
  alícuota: neto = total / (1 + alícuota) redondeado a 2 decimales, eligiendo el
  neto cuyo IVA (neto × alícuota) cierre exacto; si el redondeo no lo permite, el
  IVA es total − neto (difiere a lo sumo 1 centavo, dentro de la tolerancia de
  WSFE). Siempre ImpNeto + ImpIVA = ImpTotal y cada AlicIva cumple
  BaseImp + Importe = total de esa alícuota. El array Iva lleva una entrada por
  alícuota.
- Envío: siempre al 21 % (decisión conservadora: el flete nunca declara menos IVA
  que la tasa general). Si el contador prefiere que el flete accesorio siga la
  alícuota del bien (p. ej. 10,5 %), se cambia en `ALICUOTA_ENVIO` de
  `arca_service.py`. No hay recargos en los pedidos; si se agregan, irían al 21 %.
- Factura C: sin cambios (no discrimina IVA).
- PDF: la A muestra precio unitario y subtotal sin IVA según la alícuota de cada
  renglón, "Descuento s/IVA" (o "Ajuste s/IVA") cuando corresponde, neto gravado e
  IVA por alícuota (IVA 21 %, IVA 10,5 %, ...). La B muestra la leyenda de
  Transparencia Fiscal con el IVA contenido total. Las facturas emitidas antes de
  este cambio se siguen viendo al 21 %, como se autorizaron. El comprobante interno
  muestra el IVA incluido calculado por alícuota.
- El campo `iva` guardado en el pedido al crearlo (y el que recalcula el ajuste
  manual del total) sigue siendo informativo al 21 %; la factura no lo usa.
- Concepto "Productos" (1); moneda pesos.
- No emite notas de crédito: una factura autorizada se anula con nota de crédito
  (hacerla en "Comprobantes en línea" de ARCA mientras tanto).
- Consumidor final sin identificar: ARCA exige DNI por encima del monto que fije
  (hoy alto); si lo pide, cargar el DNI y volver a emitir.
