import { disponible, esSoloConsulta } from "./stock";

// Pedidos por WhatsApp de RAPEL.
// El número se puede cambiar con NEXT_PUBLIC_WHATSAPP_NUMBER (sólo dígitos, con 549).
export const WHATSAPP_NUMBER =
  (process.env.NEXT_PUBLIC_WHATSAPP_NUMBER || "5492494318727").replace(/\D/g, "");

function pesos(valor) {
  return "$" + Number(valor || 0).toLocaleString("es-AR");
}

export function enlaceWhatsApp(texto) {
  return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(texto)}`;
}

export function mensajeProducto(producto, cantidad = 1) {
  const sinStock = !disponible(producto);
  const lineas = [
    sinStock
      ? "Hola RAPEL, quiero consultar por este producto:"
      : "Hola RAPEL, quiero pedir este producto:",
    `• ${producto?.nombre} (código ${producto?.codigo})`,
    `Cantidad: ${cantidad}`,
  ];
  if (!esSoloConsulta(producto)) lineas.push(`Precio publicado: ${pesos(producto?.precio)} c/u`);
  return lineas.join("\n");
}

export function mensajeCarrito(items = [], total = 0) {
  const lineas = ["Hola RAPEL, quiero hacer este pedido:"];
  for (const item of items) {
    lineas.push(
      `• ${item.cantidad} x ${item.nombre} (código ${item.codigo}) - ${pesos(item.subtotal)}`
    );
  }
  lineas.push(`Total: ${pesos(total)}`);
  return lineas.join("\n");
}
