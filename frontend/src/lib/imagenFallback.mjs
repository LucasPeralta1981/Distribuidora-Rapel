// Imagen de reemplazo R.A.P.E.L para productos sin foto (p. ej. los de Icepar,
// ICP-...). Lógica pura y compartida: la usa ImagenProducto y los tests.

export const IMAGEN_SIN_FOTO = "/sin-imagen-rapel.webp";

// Valores que llegan en el campo imagen pero no son una foto.
const VALORES_VACIOS = new Set(["", "string", "null", "undefined", "none", "nan", "-", "0", "false", "sin imagen", "sin-imagen", "s/d", "n/a"]);

// Placeholders o logos de terceros (nunca mostramos el logo de Icepar ni
// "no image" genéricos de proveedores: en su lugar va el de R.A.P.E.L).
const PLACEHOLDER_AJENO = /(no[-_ ]?image|noimage|sin[-_ ]?imagen|placeholder|default[-_ ]?(img|image|product))/i;

function esLogoDeProveedor(url) {
  return /icepar/i.test(url) && /logo/i.test(url);
}

// Algunos proveedores (p. ej. Impotools) publican fotos con espacios en el
// nombre de archivo: el navegador no las carga tal cual dentro de la tienda.
// Codificamos espacios y caracteres no ASCII sólo en la ruta (no en el host).
export function codificarEspacios(url) {
  const m = /^(https?:\/\/[^\s/]+)(\/.*)$/i.exec(url);
  if (!m) return url;
  const ruta = m[2].replace(/%(?![0-9a-f]{2})/gi, "%25");
  return m[1] + encodeURI(ruta).replace(/%25([0-9a-f]{2})/gi, "%$1");
}

/** Devuelve la URL a mostrar: la del producto si es válida, si no la de R.A.P.E.L. */
export function srcImagenProducto(imagen) {
  if (typeof imagen !== "string") return IMAGEN_SIN_FOTO;
  const valor = imagen.trim();
  if (VALORES_VACIOS.has(valor.toLowerCase())) return IMAGEN_SIN_FOTO;
  let url = valor;
  if (url.startsWith("//")) url = "https:" + url;
  url = codificarEspacios(url);
  const valida =
    /^https?:\/\/[^\s/]+\.[^\s]+$/i.test(url) ||
    (url.startsWith("/") && !url.startsWith("//") && !/\s/.test(url)) ||
    /^data:image\//i.test(url);
  if (!valida) return IMAGEN_SIN_FOTO;
  if (PLACEHOLDER_AJENO.test(url) && url !== IMAGEN_SIN_FOTO) return IMAGEN_SIN_FOTO;
  if (esLogoDeProveedor(url)) return IMAGEN_SIN_FOTO;
  return url;
}

/** true si el producto no tiene foto propia (se mostrará la de R.A.P.E.L). */
export function usaImagenSinFoto(imagen) {
  return srcImagenProducto(imagen) === IMAGEN_SIN_FOTO;
}

// ---------------------------------------------------------------------------
// Imagen genérica por rubro (productos sin foto o cuya foto no carga).
// Devuelve una clave de ícono; la dibuja ImagenGenerica.js con el logo R.A.P.E.L.

const RUBROS_REPUESTO = [
  ["amortiguador", /\b(amort|amortiguador|amortig|shock)/i],
  ["filtro", /\bfiltro|\bfilt\b/i],
  ["correa", /\b(correa|co dist|kit distri|kit dist|tensor|polea|poli ?v|\d+pk\d+)/i],
  ["embrague", /\b(embrague|crapodina|volante bimasa|placa|disco de embrague|kit emb)/i],
  ["freno", /\b(fren|pastilla|disco|campana|cinta de freno|caliper|mordaza|bba fre|bomba de freno|cab fre)/i],
  ["bomba", /\b(bomba|bba)\b/i],
  ["junta", /\b(junta|reten|retén|o-?ring|empaquetadura)/i],
  ["rodamiento", /\b(ruleman|rulemán|rodamiento|maza|cubo de rueda)/i],
  ["suspension", /\b(rotula|rótula|extremo|bieleta|parrilla|buje|axial|brazo|barra|homocin|semieje|fuelle)/i],
  ["iluminacion", /\b(led|lampara|lámpara|faro|optica|óptica|farol|luz|alumbra|portalampara)/i],
  ["herramientas", /\b(llave|llaves|tubos?|pinza|destornillador|extractor|saca ?filtro|carraca|crique|criquet|eurotech|herramienta)/i],
  ["electrico", /\b(regulador|alternador|arranque|carbones|sensor|bulbo|bobina|bujia|bujía|cable|ficha|rele|relé|electro|interruptor|tecla|motor limpia)/i],
];

const POR_CATEGORIA = {
  herramientas: "herramientas",
  repuestos: "repuestos",
  lubricantes: "lubricantes",
  "neumáticos": "neumaticos",
  neumaticos: "neumaticos",
  grasas: "grasas",
  refrigerantes: "refrigerantes",
  "urea adblue": "urea",
  urea: "urea",
  revestimientos: "revestimientos",
  "calzado de seguridad": "calzado",
};

/** Clave de la imagen genérica según categoría y nombre del producto. */
export function rubroGenerico({ categoria, nombre } = {}) {
  const cat = String(categoria || "").trim().toLowerCase();
  const base = POR_CATEGORIA[cat] || (cat ? "generico" : "generico");
  if (base === "repuestos" || base === "generico") {
    const texto = String(nombre || "");
    for (const [clave, re] of RUBROS_REPUESTO) if (re.test(texto)) return clave;
  }
  return base;
}

/** Leyenda corta que acompaña a la imagen genérica. */
export function etiquetaRubro(clave, categoria) {
  const nombres = {
    herramientas: "Herramientas", repuestos: "Repuestos", lubricantes: "Lubricantes", neumaticos: "Neumáticos",
    grasas: "Grasas", refrigerantes: "Refrigerantes", urea: "Urea AdBlue", revestimientos: "Revestimientos",
    calzado: "Calzado de seguridad", amortiguador: "Amortiguadores", filtro: "Filtros", correa: "Distribución",
    embrague: "Embrague", freno: "Frenos", bomba: "Bombas", junta: "Juntas y retenes", rodamiento: "Rodamientos",
    suspension: "Tren delantero", iluminacion: "Iluminación", electrico: "Eléctrico",
  };
  return nombres[clave] || (categoria ? String(categoria) : "Producto");
}

// ---------------------------------------------------------------------------
// Reintentos de carga. Una foto válida no debe quedar reemplazada por la
// genérica por un corte momentáneo (red, proveedor lento, error antes de
// hidratar). Plan: intento 0 = URL tal cual (sin Referer); intento 1 = misma
// URL con un parámetro para saltear la caché del navegador; intento 2 = igual
// pero enviando Referer (por si el proveedor lo exige). Recién después de los
// tres fallos se muestra la genérica.
export const REINTENTOS_IMAGEN = 2;
export const ESPERA_REINTENTO_MS = [0, 700, 2000];

/** URL para el intento n (0 = original). No toca data: ni la genérica. */
export function urlConReintento(url, intento) {
  if (!intento || typeof url !== "string" || /^data:/i.test(url) || url === IMAGEN_SIN_FOTO) return url;
  const [base, hash = ""] = url.split("#");
  const sep = base.includes("?") ? "&" : "?";
  return `${base}${sep}rapel_r=${intento}${hash ? "#" + hash : ""}`;
}

/** Política de Referer para el intento n: sin Referer salvo el último intento. */
export function referrerDeIntento(intento) {
  return intento >= REINTENTOS_IMAGEN ? "strict-origin-when-cross-origin" : "no-referrer";
}

/** true si el <img> terminó de cargar pero no tiene píxeles (rota / no es imagen). */
export function imagenRota(img) {
  return Boolean(img) && img.complete === true && !(img.naturalWidth > 0);
}
