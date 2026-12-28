// Utilidades puras de la tienda (se prueban con `npm test`).

export const WHATSAPP_POR_DEFECTO = {
  whatsapp_activo: true,
  whatsapp_numero: "5492494318727",
  whatsapp_mensaje: "Hola, quiero hacer una consulta",
};

export function formatearPrecio(valor) {
  if (valor == null || valor === "" || !Number.isFinite(Number(valor))) return "";
  return "$\u00a0" + Number(valor).toLocaleString("es-AR", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
}

export function soloDigitos(numero) {
  return String(numero || "").replace(/\D/g, "");
}

export function enlaceWhatsAppA(numero, texto = "") {
  const digitos = soloDigitos(numero) || WHATSAPP_POR_DEFECTO.whatsapp_numero;
  const consulta = texto ? `?text=${encodeURIComponent(texto)}` : "";
  return `https://wa.me/${digitos}${consulta}`;
}

// Normaliza la respuesta de GET /configuracion/publica; ante cualquier dato
// faltante usa los valores por defecto (botón activo con el número de RAPEL).
export function normalizarConfiguracion(datos) {
  const base = { ...WHATSAPP_POR_DEFECTO };
  if (!datos || typeof datos !== "object") return base;
  if (typeof datos.whatsapp_activo === "boolean") base.whatsapp_activo = datos.whatsapp_activo;
  if (soloDigitos(datos.whatsapp_numero).length >= 8) base.whatsapp_numero = soloDigitos(datos.whatsapp_numero);
  if (typeof datos.whatsapp_mensaje === "string" && datos.whatsapp_mensaje.trim()) {
    base.whatsapp_mensaje = datos.whatsapp_mensaje.trim();
  }
  return base;
}

const PATRONES_YOUTUBE = [
  /youtube\.com\/watch\?(?:[^#\s]*&)?v=([A-Za-z0-9_-]{11})/,
  /youtube\.com\/(?:shorts|embed|live)\/([A-Za-z0-9_-]{11})/,
  /youtu\.be\/([A-Za-z0-9_-]{11})/,
  /youtube-nocookie\.com\/embed\/([A-Za-z0-9_-]{11})/,
];

export function idYoutube(url) {
  const texto = String(url || "").trim();
  if (/^[A-Za-z0-9_-]{11}$/.test(texto)) return texto;
  for (const patron of PATRONES_YOUTUBE) {
    const coincidencia = texto.match(patron);
    if (coincidencia) return coincidencia[1];
  }
  return "";
}

// Precio al consumidor = base × coeficiente (misma regla que el backend).
export function calcularPrecio(base, coeficiente, redondeo = "peso") {
  const valor = Number(base) * Number(coeficiente);
  if (!Number.isFinite(valor)) return null;
  if (redondeo === "centavos") return Math.round(valor * 100) / 100;
  const paso = { peso: 1, 10: 10, 100: 100 }[redondeo] || 1;
  return Math.round(valor / paso) * paso;
}

export function coeficienteDesdePorcentaje(porcentaje) {
  return Math.round((1 + Number(porcentaje) / 100) * 10000) / 10000;
}

// ---------------------------------------------------------------------------
// Precio de productos "solo consulta" visible únicamente para el ADMIN
// ---------------------------------------------------------------------------
// Aceites, neumáticos y demás artículos con venta_habilitada === false se
// muestran al cliente como "Consultar precio". El backend sólo devuelve su
// precio cuando el pedido trae el token de un ADMIN; esto decide si mostrarlo.

export const ETIQUETA_PRECIO_ADMIN = "Precio (sólo vos lo ves) · no habilitado para venta";

export function esRolAdmin(rol) {
  return String(rol || "").trim().toUpperCase() === "ADMIN";
}

function precioValido(valor) {
  if (valor == null || valor === "") return null;
  const numero = Number(valor);
  return Number.isFinite(numero) && numero > 0 ? numero : null;
}

// Precio a mostrar al admin en un producto no habilitado para la venta, o null
// (no es admin, el producto se vende normalmente o no hay precio cargado).
export function precioSoloAdmin(producto, esAdmin, precioExtra = null) {
  if (!esAdmin || !producto) return null;
  const soloConsulta = producto.venta_habilitada === false || Boolean(producto.solo_consulta);
  const propio = precioValido(producto.precio);
  // También cubre un producto habilitado que llegó sin precio (se ve "Consultar").
  if (!soloConsulta && propio != null) return null;
  return propio ?? precioValido(precioExtra);
}

// Busca el producto exacto (código o SKU) en la respuesta de un listado o de
// las sugerencias del panel.
export function precioDeRespuestaAdmin(datos, codigo) {
  const items = Array.isArray(datos) ? datos : Array.isArray(datos?.items) ? datos.items : [];
  const buscado = String(codigo || "").trim().toLowerCase();
  if (!buscado) return null;
  const producto = items.find((p) => String(p?.codigo || "").trim().toLowerCase() === buscado)
    || items.find((p) => String(p?.sku || "").trim().toLowerCase() === buscado);
  return producto ? precioValido(producto.precio) : null;
}
