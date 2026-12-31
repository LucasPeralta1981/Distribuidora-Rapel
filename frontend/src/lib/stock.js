// Un producto "a pedido" se vende sin límite de stock.
export const MAXIMO_A_PEDIDO = 999;

export function esAPedido(producto) {
  return Boolean(producto?.a_pedido);
}

export function esSoloConsulta(producto) {
  return producto?.venta_habilitada === false || Boolean(producto?.solo_consulta);
}

export function disponible(producto) {
  if (esSoloConsulta(producto)) return false;
  return esAPedido(producto) || Number(producto?.stock) > 0;
}

export function maximoPedido(producto) {
  return esAPedido(producto) ? MAXIMO_A_PEDIDO : Number(producto?.stock) || 0;
}

export function etiquetaStock(producto, conCantidad = true) {
  if (esSoloConsulta(producto)) return "Consultar precio y disponibilidad";
  if (Number(producto?.stock) > 0) {
    return conCantidad ? `${producto.stock} unidades disponibles` : "Disponible";
  }
  // Sin cartel "A pedido": se vende igual y el plazo lo muestra la ficha.
  if (esAPedido(producto)) return "Disponible";
  return "Sin stock";
}
