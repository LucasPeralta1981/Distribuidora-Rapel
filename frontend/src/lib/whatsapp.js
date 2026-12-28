import { disponible, esSoloConsulta } from "./stock";
import { codigoVisible } from "./catalogo.mjs";
import { enlaceWhatsAppA, formatearPrecio, WHATSAPP_POR_DEFECTO } from "./tienda.mjs";
import { lineaWhatsAppItem } from "./combos.mjs";

// Pedidos por WhatsApp de R.A.P.E.L. El número lo define el administrador
// (GET /configuracion/publica); NEXT_PUBLIC_WHATSAPP_NUMBER queda como respaldo.
export const WHATSAPP_NUMBER =
  (process.env.NEXT_PUBLIC_WHATSAPP_NUMBER || WHATSAPP_POR_DEFECTO.whatsapp_numero).replace(/\D/g, "");

export function enlaceWhatsApp(texto, numero = WHATSAPP_NUMBER) {
  return enlaceWhatsAppA(numero, texto);
}

export function mensajeProducto(producto, cantidad = 1) {
  const sinStock = !disponible(producto);
  const lineas = [
    sinStock
      ? "Hola, quiero consultar por este producto:"
      : "Hola, quiero pedir este producto:",
    `• ${producto?.nombre} (código ${codigoVisible(producto)})`,
    `Cantidad: ${cantidad}`,
  ];
  if (!esSoloConsulta(producto) && producto?.precio != null) {
    lineas.push(`Precio publicado: ${formatearPrecio(producto.precio)} c/u`);
  }
  return lineas.join("\n");
}

export function mensajeCarrito(items = [], total = 0) {
  const lineas = ["Hola, quiero hacer este pedido:"];
  for (const item of items) {
    if (item?.no_disponible) continue;
    lineas.push(lineaWhatsAppItem(item));
  }
  lineas.push(`Total: ${formatearPrecio(total)}`);
  return lineas.join("\n");
}
