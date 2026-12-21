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
