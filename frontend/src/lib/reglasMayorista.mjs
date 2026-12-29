// Reglas de precio mayorista (clientes B2B) por marca y rubro.
// Espejo de backend/services/mayorista_service.py para mostrar ejemplos en el
// panel; el precio que vale es siempre el que calcula el servidor.

export const FORM_VACIO = { marca: "", categoria: "", subcategoria: "", contiene: "", porcentaje: "", nombre: "", nota: "" };

export function normalizar(texto) {
  return String(texto ?? "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

export function palabras(contiene) {
  return String(contiene ?? "")
    .split(",")
    .map(normalizar)
    .filter(Boolean);
}

export function especificidad(regla) {
  return ["categoria", "subcategoria"].filter((c) => normalizar(regla?.[c])).length + (palabras(regla?.contiene).length ? 1 : 0);
}

// Redondeo a peso entero, mitad hacia arriba (igual que el servidor).
export function precioPorRegla(precio, porcentaje) {
  const centavos = Math.round(Number(precio) * 100);
  const resultado = (centavos * (100 - Number(porcentaje))) / 10000;
  return Math.floor(resultado + 0.5 + 1e-9);
}

export function aplicarPiso(valor, costo) {
  if (costo === null || costo === undefined || !(Number(costo) > 0) || valor >= Number(costo)) return { valor, topeado: false };
  return { valor: Math.ceil(Number(costo)), topeado: true };
}

export function validarRegla(form) {
  if (!String(form?.marca ?? "").trim()) return "Elegí la marca.";
  const pct = Number(form?.porcentaje);
  if (!Number.isFinite(pct) || pct <= 0 || pct > 90) return "El descuento tiene que ser mayor a 0 y hasta 90 %.";
  return "";
}

export function cuerpoRegla(form) {
  return {
    marca: String(form.marca ?? "").trim(),
    categoria: String(form.categoria ?? "").trim(),
    subcategoria: String(form.subcategoria ?? "").trim(),
    contiene: String(form.contiene ?? "").trim(),
    porcentaje: Number(form.porcentaje),
    nombre: String(form.nombre ?? "").trim(),
    nota: String(form.nota ?? "").trim(),
  };
}

export function formDesdeRegla(regla) {
  return {
    marca: regla.marca ?? "",
    categoria: regla.categoria ?? "",
    subcategoria: regla.subcategoria ?? "",
    contiene: regla.contiene ?? "",
    porcentaje: String(regla.porcentaje ?? ""),
    nombre: regla.nombre ?? "",
    nota: regla.nota ?? "",
  };
}

// "EMTOP · rubro Herramientas · nombre con: batería, inalámbrico"
export function alcanceRegla(regla) {
  const partes = [regla.marca || "—"];
  if (regla.categoria) partes.push(`rubro ${regla.categoria}`);
  if (regla.subcategoria) partes.push(`subrubro ${regla.subcategoria}`);
  if (palabras(regla.contiene).length) partes.push(`nombre con: ${regla.contiene}`);
  if (partes.length === 1) partes.push("toda la marca");
  return partes.join(" · ");
}

export function resumenVistaPrevia(v) {
  if (!v) return "";
  const partes = [`Fija el precio de ${v.aplica} producto${v.aplica === 1 ? "" : "s"}`];
  if (v.con_precio_manual) partes.push(`${v.con_precio_manual} con precio mayorista manual (gana el manual)`);
  if (v.gana_otra_regla) partes.push(`${v.gana_otra_regla} con otra regla más específica`);
  if (v.topeados_por_costo) partes.push(`${v.topeados_por_costo} quedan en el costo (no se vende debajo)`);
  if (v.sin_costo) partes.push(`${v.sin_costo} sin costo cargado`);
  return partes.join(" · ") + ".";
}

export function ordenarReglas(reglas) {
  return [...(reglas || [])].sort(
    (a, b) =>
      normalizar(a.marca).localeCompare(normalizar(b.marca)) ||
      especificidad(a) - especificidad(b) ||
      normalizar(a.categoria + a.contiene).localeCompare(normalizar(b.categoria + b.contiene)),
  );
}
