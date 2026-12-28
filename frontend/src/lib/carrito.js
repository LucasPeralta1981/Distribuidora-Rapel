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
