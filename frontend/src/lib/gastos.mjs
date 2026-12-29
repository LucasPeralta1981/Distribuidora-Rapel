// Gastos de la empresa (admin-hoy). Funciones puras: se prueban con `npm test`.

export const GASTO_VACIO = {
  fecha: "",
  categoria: "",
  proveedor: "",
  descripcion: "",
  importe_total: "",
  iva: "",
  medio_pago: "",
  comprobante: null,
  fijo_mensual: false,
};

// "1.234,56" o "1234.56" -> 1234.56 (NaN si no es un número).
export function leerImporte(texto) {
  const crudo = String(texto ?? "").trim().replace(/\s|\$/g, "");
  if (!crudo) return NaN;
  // Con coma: la coma es el decimal. Sin coma, "24.200" (grupos de 3) son miles.
  const normal = crudo.includes(",")
    ? crudo.replace(/\./g, "").replace(",", ".")
    : /^\d{1,3}(\.\d{3})+$/.test(crudo) ? crudo.replace(/\./g, "") : crudo;
  const n = Number(normal);
  return Number.isFinite(n) ? Math.round(n * 100) / 100 : NaN;
}

// IVA contenido en un total con 21 % (para el botón "calcular 21 %").
export function ivaContenido(total, alicuota = 21) {
  const t = leerImporte(total);
  if (!(t > 0)) return "";
  const iva = Math.round((t - t / (1 + alicuota / 100)) * 100) / 100;
  return String(iva).replace(".", ",");
}

// Arma el cuerpo para POST/PUT o devuelve { error }.
export function cuerpoGasto(gasto) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(gasto?.fecha || ""))) return { error: "Indicá la fecha." };
  if (!gasto?.categoria) return { error: "Elegí una categoría." };
  const total = leerImporte(gasto.importe_total);
  if (!(total > 0)) return { error: "El importe total tiene que ser mayor a cero." };
  const ivaTexto = String(gasto.iva ?? "").trim();
  const iva = ivaTexto ? leerImporte(ivaTexto) : null;
  if (ivaTexto && !(iva >= 0)) return { error: "El IVA no es un número válido." };
  if (iva !== null && iva >= total) return { error: "El IVA tiene que ser menor que el importe total." };
  return {
    cuerpo: {
      fecha: gasto.fecha,
      categoria: gasto.categoria,
      proveedor: String(gasto.proveedor || "").trim(),
      descripcion: String(gasto.descripcion || "").trim(),
      importe_total: total,
      iva: iva || null,
      medio_pago: gasto.medio_pago || "",
      comprobante: gasto.comprobante || null,
      fijo_mensual: Boolean(gasto.fijo_mensual),
    },
  };
}

// Para editar: el gasto guardado -> formulario.
export function formularioDesde(gasto) {
  const texto = (v) => (v === null || v === undefined || v === "" ? "" : String(v).replace(".", ","));
  return {
    fecha: gasto?.fecha || "",
    categoria: gasto?.categoria || "",
    proveedor: gasto?.proveedor || "",
    descripcion: gasto?.descripcion || "",
    importe_total: texto(gasto?.importe_total),
    iva: texto(gasto?.iva),
    medio_pago: gasto?.medio_pago || "",
    comprobante: gasto?.comprobante || null,
    fijo_mensual: Boolean(gasto?.fijo_mensual),
  };
}

export function mesActual(ahora = new Date()) {
  // Mes en hora de Argentina (UTC-3).
  const ar = new Date(ahora.getTime() - 3 * 3600 * 1000);
  return `${ar.getUTCFullYear()}-${String(ar.getUTCMonth() + 1).padStart(2, "0")}`;
}

export function moverMes(mes, cantidad) {
  const [a, m] = String(mes).split("-").map(Number);
  const total = a * 12 + (m - 1) + cantidad;
  return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, "0")}`;
}

const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
export function nombreMesLargo(mes) {
  const [a, m] = String(mes).split("-").map(Number);
  return MESES[m - 1] ? `${MESES[m - 1]} ${a}` : String(mes);
}

export function primerDiaDe(mes, hoy = mesActual()) {
  // Fecha por defecto del formulario: hoy si es el mes que se mira, si no el día 1.
  if (mes === hoy) {
    const ar = new Date(Date.now() - 3 * 3600 * 1000);
    return ar.toISOString().slice(0, 10);
  }
  return `${mes}-01`;
}
