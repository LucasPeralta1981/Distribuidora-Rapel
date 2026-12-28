// Funciones puras de las Etapas 2 y 3 (sin dependencias del navegador) para poder testearlas.

export function pesos(valor) {
  if (valor === null || valor === undefined || valor === "" || Number.isNaN(Number(valor))) return "—";
  return `$${Number(valor).toLocaleString("es-AR", { maximumFractionDigits: 2 })}`;
}

export function porcentaje(valor) {
  if (valor === null || valor === undefined || Number.isNaN(Number(valor))) return "—";
  return `${Number(valor).toLocaleString("es-AR", { maximumFractionDigits: 1 })} %`;
}

// Mes "2026-11" → "nov 2026".
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
export function nombreMes(mes) {
  const m = String(mes || "").match(/^(\d{4})-(\d{2})$/);
  if (!m) return String(mes || "");
  return `${MESES[Number(m[2]) - 1]} ${m[1]}`;
}

export function fechaCorta(iso) {
  if (!iso) return "—";
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return String(iso);
  return fecha.toLocaleDateString("es-AR");
}

export function fechaHora(iso) {
  if (!iso) return "—";
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return String(iso);
  return fecha.toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short" });
}

// Valor con el que se comparan ofertas: costo y, si falta, precio.
export function valorComparable(oferta) {
  for (const campo of ["costo", "precio"]) {
    const v = Number(oferta?.[campo]);
    if (Number.isFinite(v) && v > 0) return v;
  }
  return null;
}

export function ofertaMasBarata(ofertas = []) {
  let mejor = null;
  for (const oferta of ofertas) {
    const v = valorComparable(oferta);
    if (v !== null && (mejor === null || v < valorComparable(mejor))) mejor = oferta;
  }
  return mejor;
}

export const ESTADOS_SERIAL = [
  ["VENDIDO", "Vendido"],
  ["EN_GARANTIA", "En garantía"],
  ["FALLA_REPORTADA", "Falla reportada"],
  ["REEMPLAZADO", "Reemplazado"],
];

export const CATEGORIAS_GASTO = [
  ["fijos", "Fijos"],
  ["fletes", "Fletes"],
  ["comisiones", "Comisiones"],
  ["impuestos", "Impuestos"],
  ["servicios", "Servicios"],
  ["otros", "Otros"],
];

export const ESTADOS_CLIENTE = [
  ["ACTIVO", "Activo"],
  ["MAYORISTA", "Mayorista"],
  ["VIP", "VIP"],
  ["MOROSO", "Moroso"],
  ["INACTIVO", "Inactivo (no puede ingresar)"],
  ["BLOQUEADO", "Bloqueado (no puede ingresar)"],
];

export function estadoSinAcceso(estado) {
  return ["INACTIVO", "BLOQUEADO"].includes(String(estado || "").toUpperCase());
}

// Valida el formulario de gasto antes de mandarlo. Devuelve el texto del error o "".
export function validarGasto(gasto) {
  const monto = Number(gasto?.monto);
  if (!CATEGORIAS_GASTO.some(([c]) => c === gasto?.categoria)) return "Elegí una categoría.";
  if (!Number.isFinite(monto) || monto <= 0) return "El monto tiene que ser mayor a cero.";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(gasto?.fecha || ""))) return "Indicá la fecha.";
  if (gasto?.recurrente && gasto?.hasta && gasto.hasta < gasto.fecha) return "La fecha 'hasta' es anterior al inicio.";
  return "";
}

// Precio con descuento especial (para mostrar): nunca negativo.
export function aplicarDescuento(precio, porcentajeDescuento) {
  const p = Number(precio) || 0;
  const d = Math.min(90, Math.max(0, Number(porcentajeDescuento) || 0));
  return Math.round(p * (1 - d / 100) * 100) / 100;
}

// Proyección: suma de los próximos meses.
export function totalProyectado(proyeccion = []) {
  return Math.round(proyeccion.reduce((suma, fila) => suma + (Number(fila.ventas) || 0), 0) * 100) / 100;
}

// Texto corto para una fila de auditoría (qué campos cambiaron).
export function resumenCambio(fila) {
  const antes = fila?.antes && typeof fila.antes === "object" ? fila.antes : {};
  const despues = fila?.despues && typeof fila.despues === "object" ? fila.despues : {};
  const claves = [...new Set([...Object.keys(antes), ...Object.keys(despues)])];
  if (!claves.length) return fila?.antes === null && fila?.despues ? "alta" : "—";
  return claves
    .slice(0, 6)
    .map((k) => `${k}: ${mostrar(antes[k])} → ${mostrar(despues[k])}`)
    .join(" · ");
}

function mostrar(valor) {
  if (valor === undefined || valor === null || valor === "") return "∅";
  if (typeof valor === "object") return JSON.stringify(valor).slice(0, 40);
  return String(valor).slice(0, 40);
}
