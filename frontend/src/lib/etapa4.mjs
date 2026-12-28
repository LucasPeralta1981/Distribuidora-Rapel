// Funciones puras de la Etapa 4 (pagos y seguridad), sin dependencias del navegador.

export const NOMBRES_MEDIOS = {
  MERCADOPAGO: "Mercado Pago",
  TRANSFERENCIA: "Transferencia bancaria",
  EFECTIVO: "Efectivo al retirar",
  CUENTA_CORRIENTE: "Cuenta corriente",
};

export function nombreMedio(codigo) {
  return NOMBRES_MEDIOS[String(codigo || "").toUpperCase()] || String(codigo || "—");
}

// El backend puede responder detail como texto, como lista (validación) o como objeto { codigo, mensaje }.
export function textoError(detalle, porDefecto = "No se pudo completar la operación.") {
  if (!detalle) return porDefecto;
  if (typeof detalle === "string") return detalle;
  if (Array.isArray(detalle)) return detalle.map((d) => d?.msg || String(d)).join(". ") || porDefecto;
  if (typeof detalle === "object") return detalle.mensaje || detalle.detail || porDefecto;
  return porDefecto;
}

export function codigoError(detalle) {
  return detalle && typeof detalle === "object" && !Array.isArray(detalle) ? detalle.codigo || "" : "";
}

// Mantiene el medio elegido si sigue disponible; si no, el primero de la lista.
export function medioInicial(metodos, actual) {
  const codigos = (metodos || []).map((m) => m.codigo);
  if (actual && codigos.includes(actual)) return actual;
  return codigos[0] || "";
}

export const MAX_COMPROBANTE = 5 * 1024 * 1024;
const TIPOS_COMPROBANTE = ["application/pdf", "image/jpeg", "image/png", "image/webp"];

export function validarComprobante(archivo) {
  if (!archivo) return "Elegí el archivo del comprobante.";
  if (!archivo.size) return "El archivo está vacío.";
  if (archivo.size > MAX_COMPROBANTE) return "El comprobante supera 5 MB.";
  if (archivo.type && !TIPOS_COMPROBANTE.includes(archivo.type)) return "Subí un PDF, JPG, PNG o WEBP.";
  return "";
}

export function motivoValido(texto) {
  return String(texto || "").trim().length >= 5;
}

export function nivelRiesgo(puntaje) {
  const p = Number(puntaje) || 0;
  if (p >= 70) return { texto: "Alto", clase: "bg-red-100 text-red-800" };
  if (p >= 40) return { texto: "Medio", clase: "bg-amber-100 text-amber-800" };
  return { texto: "Bajo", clase: "bg-emerald-100 text-emerald-800" };
}

export function etiquetaIntegridad(valor) {
  return { OK: "Íntegro", SIN_SELLO: "Sin sello (pedido anterior)", ALTERADO: "¡Importes alterados!" }[valor] || "—";
}
