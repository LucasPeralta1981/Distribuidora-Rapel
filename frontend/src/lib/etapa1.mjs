// Funciones puras de la Etapa 1 (sin dependencias del navegador) para poder testearlas.

// Los precios de la tienda YA incluyen IVA: el total no cambia, solo se informa
// cuánto IVA contiene (total / 1,21).
export function desgloseIvaIncluido(total, alicuota = 0.21) {
  const importe = Math.max(0, Math.round(Number(total || 0) * 100) / 100);
  const neto = Math.round((importe / (1 + alicuota)) * 100) / 100;
  const iva = Math.round((importe - neto) * 100) / 100;
  return { total: importe, neto, iva };
}

export const TIPOS_ACTIVIDAD = [
  "visita",
  "vista_producto",
  "busqueda",
  "click_whatsapp",
  "consulta",
  "agregar_carrito",
];

// Las variables NEXT_PUBLIC_* se activan solo con "1" / "true" / "si".
export function banderaActiva(valor) {
  return ["1", "true", "si", "sí", "on"].includes(String(valor || "").trim().toLowerCase());
}

// Código del producto si la ruta es la ficha /productos/<codigo>.
export function codigoDeRutaProducto(ruta) {
  const m = String(ruta || "").match(/^\/productos\/([^/?#]+)\/?$/);
  if (!m) return null;
  try {
    return decodeURIComponent(m[1]);
  } catch {
    return m[1];
  }
}

// Las páginas del panel y de cuenta no se registran.
export function rutaRegistrable(ruta) {
  const r = String(ruta || "");
  return r.startsWith("/") && !r.startsWith("/admin") && !r.startsWith("/restablecer-password");
}

export function armarEvento(tipo, datos = {}, sessionId = "") {
  if (!TIPOS_ACTIVIDAD.includes(tipo) || !/^[A-Za-z0-9_-]{8,64}$/.test(sessionId)) return null;
  const evento = { tipo, session_id: sessionId };
  if (datos.ruta) evento.ruta = String(datos.ruta).split("?")[0].slice(0, 200);
  if (datos.producto) evento.producto = String(datos.producto).slice(0, 80);
  if (tipo === "busqueda") {
    const termino = String(datos.termino || "").trim().replace(/\s+/g, " ").toLowerCase().slice(0, 100);
    if (termino.length < 2) return null;
    evento.termino = termino;
  }
  return evento;
}

// Ruta del documento de factura (formato presupuesto) de un pedido.
export function rutaFacturaPedido(pedidoId) {
  return `/admin/presupuestos?pedido=${encodeURIComponent(pedidoId)}&tipo=factura`;
}
