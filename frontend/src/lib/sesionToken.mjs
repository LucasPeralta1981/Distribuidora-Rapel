// Utilidades puras de sesión (sin React) para poder probarlas con node --test.

// Lee el vencimiento (exp, en segundos) de un JWT sin validarlo. null si no se puede leer.
export function vencimientoToken(token) {
  if (typeof token !== "string") return null;
  const partes = token.split(".");
  if (partes.length !== 3) return null;
  try {
    const base64 = partes[1].replace(/-/g, "+").replace(/_/g, "/");
    const relleno = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const texto = typeof atob === "function" ? atob(relleno) : Buffer.from(relleno, "base64").toString("binary");
    const datos = JSON.parse(texto);
    return typeof datos.exp === "number" ? datos.exp : null;
  } catch {
    return null;
  }
}

// true si el token ya venció (con 30 s de margen). Un token ilegible se considera vencido;
// uno sin "exp" no se puede juzgar acá y se deja pasar (el servidor decide).
export function tokenVencido(token, ahoraMs = Date.now()) {
  if (typeof token !== "string" || token.split(".").length !== 3) return true;
  const exp = vencimientoToken(token);
  if (exp === null) {
    try {
      const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      JSON.parse(typeof atob === "function" ? atob(base64 + "=".repeat((4 - (base64.length % 4)) % 4)) : "{}");
      return false;
    } catch {
      return true;
    }
  }
  return exp * 1000 <= ahoraMs + 30_000;
}

// ¿Es una respuesta 401 de nuestra API a un pedido autenticado (no de /auth/)?
export function esSesionVencida({ status, url, apiUrl, conToken }) {
  if (status !== 401 || !conToken || typeof url !== "string") return false;
  const base = String(apiUrl || "").replace(/\/+$/, "");
  if (!base || !url.startsWith(base)) return false;
  const ruta = url.slice(base.length);
  return !ruta.startsWith("/auth/");
}

// Total de unidades de un carrito tal como lo devuelve GET /carrito/{email}.
export function unidadesCarrito(carrito) {
  const items = Array.isArray(carrito?.items) ? carrito.items : [];
  return items.reduce((total, item) => {
    const cantidad = Number(item?.cantidad);
    return Number.isInteger(cantidad) && cantidad > 0 ? total + cantidad : total;
  }, 0);
}

// Texto del globito: hasta 99, luego "99+".
export function textoGlobito(unidades) {
  const n = Number(unidades) || 0;
  if (n <= 0) return "";
  return n > 99 ? "99+" : String(n);
}

export const MENSAJE_SESION_VENCIDA = "Tu sesión venció, ingresá de nuevo";

export const CLAVE_AVISO_SESION = "rapelSesionVencida";
export const CLAVE_EMAIL_RECORDADO = "rapelEmailRecordado";
