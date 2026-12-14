// Un producto "a pedido" se vende sin límite de stock.
export const MAXIMO_A_PEDIDO = 999;

export function esAPedido(producto) {
  return Boolean(producto?.a_pedido);
}

export function disponible(producto) {
  return esAPedido(producto) || Number(producto?.stock) > 0;
}

export function maximoPedido(producto) {
  return esAPedido(producto) ? MAXIMO_A_PEDIDO : Number(producto?.stock) || 0;
}

export function etiquetaStock(producto, conCantidad = true) {
  if (Number(producto?.stock) > 0) {
    return conCantidad ? `${producto.stock} unidades disponibles` : "Disponible";
  }
  if (esAPedido(producto)) return "A pedido";
  return "Sin stock";
}
