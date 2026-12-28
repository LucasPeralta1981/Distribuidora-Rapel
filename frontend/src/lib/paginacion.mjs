// Catálogo paginado: estado de filtros <-> URL <-> consulta al backend.
// Funciones puras (se prueban con `npm test`).
import { filtrarProductos, marcaVisible, normalizarTexto } from "./catalogo.mjs";

export const POR_PAGINA_TIENDA = 24;
export const LIMITE_MAXIMO = 100;
export const ORDENES_TIENDA = ["relevancia", "precio-asc", "precio-desc", "nombre"];

// Claves que viajan en la URL de /productos (enlace para compartir).
const CLAVES_TEXTO = ["buscar", "categoria", "subcategoria", "marca", "orden"];
const CLAVES_BOOLEANAS = ["disponible", "destacado", "oferta", "a_pedido"];
const CLAVES_NUMERO = ["precio_min", "precio_max"];

export const ESTADO_VACIO = Object.freeze({
  buscar: "",
  categoria: "",
  subcategoria: "",
  marca: "",
  orden: "relevancia",
  disponible: false,
  destacado: false,
  oferta: false,
  a_pedido: false,
  precio_min: "",
  precio_max: "",
});

function leer(parametros, clave) {
  if (!parametros) return null;
  if (typeof parametros.get === "function") return parametros.get(clave);
  return parametros[clave] ?? null;
}

function esVerdadero(valor) {
  return ["1", "true", "si", "sí"].includes(String(valor ?? "").toLowerCase());
}

function numeroValido(valor) {
  const texto = String(valor ?? "").trim().replace(",", ".");
  if (!texto) return "";
  const numero = Number(texto);
  return Number.isFinite(numero) && numero >= 0 ? String(numero) : "";
}

// URLSearchParams (o un objeto) -> estado de filtros.
export function estadoDesdeUrl(parametros) {
  const estado = { ...ESTADO_VACIO };
  for (const clave of CLAVES_TEXTO) {
    const valor = String(leer(parametros, clave) ?? "").trim();
    if (valor) estado[clave] = valor.slice(0, 120);
  }
  if (!ORDENES_TIENDA.includes(estado.orden)) estado.orden = "relevancia";
  for (const clave of CLAVES_BOOLEANAS) estado[clave] = esVerdadero(leer(parametros, clave));
  for (const clave of CLAVES_NUMERO) estado[clave] = numeroValido(leer(parametros, clave));
  return estado;
}

// Estado -> query string para la URL de la tienda (sin valores por defecto).
export function queryDesdeEstado(estado) {
  const query = new URLSearchParams();
  for (const clave of CLAVES_TEXTO) {
    const valor = String(estado?.[clave] ?? "").trim();
    if (!valor || (clave === "orden" && valor === "relevancia")) continue;
    query.set(clave, valor);
  }
  for (const clave of CLAVES_BOOLEANAS) if (estado?.[clave]) query.set(clave, "1");
  for (const clave of CLAVES_NUMERO) {
    const valor = numeroValido(estado?.[clave]);
    if (valor) query.set(clave, valor);
  }
  return query.toString();
}

export function urlTienda(estado) {
  const query = queryDesdeEstado(estado);
  return query ? `/productos?${query}` : "/productos";
}

// Estado + página -> ruta del backend (GET /productos/listado?...).
export function rutaListado(estado, { pagina = 1, limite = POR_PAGINA_TIENDA, facetas = true } = {}) {
  const query = new URLSearchParams(queryDesdeEstado(estado));
  query.set("pagina", String(Math.max(1, Number(pagina) || 1)));
  query.set("limite", String(Math.min(LIMITE_MAXIMO, Math.max(1, Number(limite) || POR_PAGINA_TIENDA))));
  if (!facetas) query.set("facetas", "false");
  return `/productos/listado?${query.toString()}`;
}

// Junta páginas del scroll infinito sin repetir artículos.
export function agregarPagina(actuales, nuevos) {
  const vistos = new Set((actuales || []).map((p) => p.codigo));
  return [...(actuales || []), ...(nuevos || []).filter((p) => p && !vistos.has(p.codigo))];
}

export function hayFiltrosActivos(estado) {
  return queryDesdeEstado(estado) !== "";
}

function contar(lista, obtener) {
  const mapa = new Map();
  for (const item of lista) {
    const valor = String(obtener(item) || "").trim();
    if (!valor || valor === "string") continue;
    mapa.set(valor, (mapa.get(valor) || 0) + 1);
  }
  return [...mapa.entries()]
    .sort((a, b) => a[0].localeCompare(b[0], "es"))
    .map(([valor, cantidad]) => ({ valor, cantidad }));
}

// Respaldo si el backend publicado todavía no tiene /productos/listado:
// arma la misma respuesta a partir del catálogo completo (comportamiento viejo).
export function listadoLocal(productos, estado, { pagina = 1, limite = POR_PAGINA_TIENDA } = {}) {
  const catalogo = (Array.isArray(productos) ? productos : []).filter(
    (p) => p.categoria && p.categoria !== "string"
  );
  const base = filtrarProductos(catalogo, {
    busqueda: estado?.buscar || "",
    marca: "",
    categoria: "",
    soloConStock: Boolean(estado?.disponible),
    orden: estado?.orden || "relevancia",
  }).filter((p) =>
    (!estado?.destacado || p.destacado) &&
    (!estado?.a_pedido || p.a_pedido) &&
    (!estado?.oferta || Number(p.precio_oferta) > 0) &&
    (!estado?.subcategoria || normalizarTexto(p.tipo) === normalizarTexto(estado.subcategoria)) &&
    (estado?.precio_min === "" || estado?.precio_min == null || Number(p.precio) >= Number(estado.precio_min)) &&
    (estado?.precio_max === "" || estado?.precio_max == null || Number(p.precio) <= Number(estado.precio_max))
  );
  const enCategoria = base.filter((p) => !estado?.categoria || p.categoria === estado.categoria);
  const filtrados = enCategoria.filter(
    (p) => !estado?.marca || normalizarTexto(marcaVisible(p)) === normalizarTexto(estado.marca)
  );
  const tamanio = Math.min(LIMITE_MAXIMO, Math.max(1, Number(limite) || POR_PAGINA_TIENDA));
  const numero = Math.max(1, Number(pagina) || 1);
  const inicio = (numero - 1) * tamanio;
  return {
    items: filtrados.slice(inicio, inicio + tamanio),
    total: filtrados.length,
    pagina: numero,
    limite: tamanio,
    paginas: filtrados.length ? Math.ceil(filtrados.length / tamanio) : 0,
    hay_mas: inicio + tamanio < filtrados.length,
    facetas: {
      categorias: contar(base, (p) => p.categoria),
      marcas: contar(enCategoria, marcaVisible),
      subcategorias: estado?.categoria ? contar(base.filter((p) => p.categoria === estado.categoria), (p) => p.tipo) : [],
    },
  };
}

// Normaliza la respuesta del backend (o del respaldo) para la vista.
export function normalizarListado(datos) {
  const items = Array.isArray(datos?.items) ? datos.items : [];
  return {
    items,
    total: Number.isFinite(Number(datos?.total)) ? Number(datos.total) : items.length,
    pagina: Number(datos?.pagina) || 1,
    hayMas: Boolean(datos?.hay_mas),
    facetas: datos?.facetas || null,
  };
}

// ---------------------------------------------------------------------------
// Panel: GET /productos/admin/listado
// ---------------------------------------------------------------------------
export const POR_PAGINA_ADMIN = 50;
export const FILTROS_ADMIN_VACIOS = Object.freeze({
  buscar: "",
  categoria: "",
  subcategoria: "",
  marca: "",
  proveedor: "",
  estado: "activos",
  venta: "",
  sin_sku: false,
});

export function rutaListadoAdmin(filtros, { pagina = 1, limite = POR_PAGINA_ADMIN, facetas = true, orden = "codigo" } = {}) {
  const query = new URLSearchParams();
  for (const clave of ["buscar", "categoria", "subcategoria", "marca", "proveedor", "venta"]) {
    const valor = String(filtros?.[clave] ?? "").trim();
    if (valor) query.set(clave, valor);
  }
  const estado = ["activos", "inactivos", "todos"].includes(filtros?.estado) ? filtros.estado : "activos";
  query.set("estado", estado);
  if (filtros?.sin_sku) query.set("sin_sku", "true");
  query.set("orden", orden);
  query.set("pagina", String(Math.max(1, Number(pagina) || 1)));
  query.set("limite", String(Math.min(LIMITE_MAXIMO, Math.max(1, Number(limite) || POR_PAGINA_ADMIN))));
  if (!facetas) query.set("facetas", "false");
  return `/productos/admin/listado?${query.toString()}`;
}

// Buscador corto para los selectores del panel (comparador, presupuestos).
export function rutaSugerencias(texto, limite = 12, estado = "activos") {
  const termino = String(texto || "").trim();
  if (termino.length < 2) return null;
  return rutaListadoAdmin({ buscar: termino, estado }, { pagina: 1, limite, facetas: false, orden: "nombre" });
}

export function valoresFaceta(lista) {
  return (Array.isArray(lista) ? lista : []).map((g) => (typeof g === "string" ? g : g?.valor)).filter(Boolean);
}
