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

/** Devuelve la URL a mostrar: la del producto si es válida, si no la de R.A.P.E.L. */
export function srcImagenProducto(imagen) {
  if (typeof imagen !== "string") return IMAGEN_SIN_FOTO;
  const valor = imagen.trim();
  if (VALORES_VACIOS.has(valor.toLowerCase())) return IMAGEN_SIN_FOTO;
  let url = valor;
  if (url.startsWith("//")) url = "https:" + url;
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
