// Panel → Editar productos y precios: rubros (subcategorías) por categoría y
// cambios masivos de venta / visibilidad (POST /productos/estado-masivo).

export const ACCIONES_ESTADO = Object.freeze([
  { valor: "habilitar_venta", texto: "Habilitar para la venta", verbo: "se habilitan para la venta" },
  { valor: "solo_consulta", texto: "Pasar a sólo consulta", verbo: "pasan a sólo consulta" },
  { valor: "mostrar", texto: "Mostrar en la tienda", verbo: "se muestran en la tienda" },
  { valor: "ocultar", texto: "Ocultar de la tienda", verbo: "se ocultan de la tienda" },
]);

export const MOTIVO_MINIMO = 5;

// Aceites (Lubricantes) y neumáticos nunca se venden por carrito (misma regla que el backend).
const CATEGORIAS_SIEMPRE_CONSULTA = ["lubricantes", "aceites", "neumaticos"];

function normalizar(texto) {
  return String(texto ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase();
}

export function esCategoriaSoloConsulta(categoria) {
  return CATEGORIAS_SIEMPRE_CONSULTA.includes(normalizar(categoria));
}

export function accionEstado(valor) {
  return ACCIONES_ESTADO.find((a) => a.valor === valor) || null;
}

/** Ruta para pedir los rubros (con cantidad) de una categoría. */
export function rutaRubros(categoria, estado = "activos") {
  const query = new URLSearchParams({ categoria: String(categoria || "").trim(), solo: "rubros" });
  if (estado && estado !== "activos") query.set("estado", estado);
  return `/productos/admin/opciones?${query.toString()}`;
}

/**
 * Normaliza la respuesta de /admin/opciones?solo=rubros.
 * Devuelve null si el backend todavía no conoce los rubros (hay que redesplegar).
 */
export function rubrosDesdeRespuesta(datos) {
  if (!datos || !Array.isArray(datos.rubros)) return null;
  return datos.rubros
    .map((g) => (typeof g === "string" ? { valor: g, cantidad: null } : { valor: g?.valor, cantidad: g?.cantidad ?? null }))
    .filter((g) => g.valor);
}

/** "FRENOS (3.876)" */
export function etiquetaConCantidad(opcion) {
  if (!opcion) return "";
  const valor = typeof opcion === "string" ? opcion : opcion.valor;
  const cantidad = typeof opcion === "string" ? null : opcion.cantidad;
  return cantidad == null ? valor : `${valor} (${Number(cantidad).toLocaleString("es-AR")})`;
}

/** Mapa categoría → cantidad desde ``conteos.categorias``. */
export function conteosCategorias(datos) {
  const mapa = {};
  for (const g of Array.isArray(datos?.conteos?.categorias) ? datos.conteos.categorias : []) {
    if (g?.valor) mapa[g.valor] = g.cantidad;
  }
  return mapa;
}

const CLAVES_FILTRO = ["categoria", "rubro", "marca", "proveedor", "texto"];

export function hayFiltro(filtro) {
  return CLAVES_FILTRO.some((clave) => String(filtro?.[clave] ?? "").trim());
}

/** Cuerpo de POST /productos/estado-masivo. */
export function cuerpoEstadoMasivo(filtro, { accion, estado = "activos", dryRun = true, motivo = "" } = {}) {
  const cuerpo = { accion, dry_run: dryRun };
  for (const clave of CLAVES_FILTRO) {
    const valor = String(filtro?.[clave] ?? "").trim();
    if (valor) cuerpo[clave] = valor;
  }
  if (accion === "habilitar_venta" || accion === "solo_consulta") cuerpo.estado = estado || "activos";
  if (!dryRun) cuerpo.motivo = String(motivo || "").trim();
  return cuerpo;
}

/** Devuelve el error a mostrar antes de enviar, o "" si se puede enviar. */
export function validarEstadoMasivo(filtro, { accion, dryRun = true, motivo = "" } = {}) {
  if (!accionEstado(accion)) return "Elegí qué hacer con los productos.";
  if (!hayFiltro(filtro)) return "Elegí al menos un filtro: categoría, rubro, marca, proveedor o texto.";
  if (!dryRun && String(motivo || "").trim().length < MOTIVO_MINIMO) {
    return `Indicá el motivo (mínimo ${MOTIVO_MINIMO} caracteres). Queda registrado en Auditoría.`;
  }
  return "";
}

/** Resumen de la vista previa o del resultado. */
export function resumenEstadoMasivo(datos) {
  if (!datos) return "";
  const accion = accionEstado(datos.accion);
  const n = Number(datos.dry_run ? datos.afectados : datos.modificados ?? datos.afectados) || 0;
  const partes = [`${n.toLocaleString("es-AR")} productos ${accion ? accion.verbo : "cambian"}`];
  if (datos.ya_estaban) partes.push(`${Number(datos.ya_estaban).toLocaleString("es-AR")} ya estaban así`);
  if (datos.omitidos_solo_consulta) {
    partes.push(`${Number(datos.omitidos_solo_consulta).toLocaleString("es-AR")} aceites/neumáticos se saltean (siempre sólo consulta)`);
  }
  return `${partes.join(" · ")}.`;
}

/** Texto para window.confirm antes de aplicar. */
export function confirmacionEstadoMasivo(datos) {
  const accion = accionEstado(datos?.accion);
  const n = Number(datos?.afectados || 0).toLocaleString("es-AR");
  return `${accion ? accion.texto : "Cambiar"}: ${n} productos.\n\n¿Confirmás? Queda registrado en Auditoría con el motivo.`;
}
