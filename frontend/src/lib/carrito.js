import { API_URL, authFetch, getCurrentUser } from "./api";
import { registrarActividad } from "./actividad";
import { avisarCambioCarrito } from "./contadorCarrito";

// Agrega un producto al carrito del usuario logueado. Devuelve false si no hay sesión.
export async function agregarProductoAlCarrito(producto, cantidad = 1) {
  const usuario = getCurrentUser();
  if (!usuario) return false;
  const respuesta = await authFetch(`${API_URL}/carrito/agregar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      cliente_email: usuario.email,
      codigo_producto: producto.codigo,
      cantidad,
    }),
  });
  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) throw new Error(datos.detail || "No se pudo agregar el producto.");
  registrarActividad("agregar_carrito", { producto: producto.codigo });
  avisarCambioCarrito(datos?.carrito);
  return true;
}

// Agrega una opción de compra de una oferta del día (combo) como una sola línea.
// El precio lo pone el servidor. Devuelve false si no hay sesión.
export async function agregarComboAlCarrito(ofertaId, opcionId, cantidad = 1) {
  const usuario = getCurrentUser();
  if (!usuario) return false;
  const respuesta = await authFetch(`${API_URL}/carrito/agregar-combo`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cliente_email: usuario.email, oferta_id: ofertaId, opcion_id: opcionId, cantidad }),
  });
  const datos = await respuesta.json().catch(() => ({}));
  if (respuesta.status === 401) return false;
  if (!respuesta.ok) {
    if (respuesta.status === 404 || respuesta.status === 405) {
      throw new Error("La compra de combos todavía no está habilitada. Consultanos por WhatsApp.");
    }
    throw new Error(typeof datos.detail === "string" ? datos.detail : "No se pudo agregar el combo.");
  }
  registrarActividad("agregar_carrito", { producto: `combo:${opcionId}` });
  avisarCambioCarrito();
  return true;
}
