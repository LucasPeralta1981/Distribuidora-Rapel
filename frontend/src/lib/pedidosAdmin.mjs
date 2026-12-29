// Estados de pedido en el panel de administración.
// Un pedido PAGADO (Mercado Pago o transferencia aprobada) todavía hay que
// prepararlo: se muestra junto con los PENDIENTE y primero en la lista.

export const ESTADOS_PARA_PREPARAR = ["PENDIENTE", "PAGADO"];

const normalizar = (estado) => String(estado || "").trim().toUpperCase();

export function esParaPreparar(pedido) {
  return ESTADOS_PARA_PREPARAR.includes(normalizar(pedido?.estado));
}

export function esPagadoParaPreparar(pedido) {
  return normalizar(pedido?.estado) === "PAGADO";
}

// Pagados primero; el resto mantiene el orden en que llegó.
export function ordenarParaPreparar(pedidos) {
  const lista = Array.isArray(pedidos) ? pedidos : [];
  return lista
    .map((pedido, indice) => ({ pedido, indice }))
    .sort((a, b) => (esPagadoParaPreparar(b.pedido) - esPagadoParaPreparar(a.pedido)) || (a.indice - b.indice))
    .map(({ pedido }) => pedido);
}

// Une listados (p. ej. /admin/pedidos/pendientes y /admin/pedidos) sin repetir
// pedidos y dejando solo los que hay que preparar. Sirve mientras el servidor
// todavía no incluya los pagados en "pendientes".
export function combinarParaPreparar(...listados) {
  const vistos = new Set();
  const resultado = [];
  for (const listado of listados) {
    for (const pedido of Array.isArray(listado) ? listado : []) {
      const id = String(pedido?._id ?? "");
      if (!esParaPreparar(pedido) || (id && vistos.has(id))) continue;
      if (id) vistos.add(id);
      resultado.push(pedido);
    }
  }
  return ordenarParaPreparar(resultado);
}

export function textoEstadoPedido(estado) {
  switch (normalizar(estado)) {
    case "PENDIENTE": return "Pendiente";
    case "PAGADO": return "Pagado · para preparar";
    case "PREPARANDO": return "Preparando";
    case "DESPACHADO": return "Despachado";
    case "ENTREGADO": return "Entregado";
    case "CANCELADO": return "Cancelado";
    case "RECHAZADO": return "Pago rechazado";
    default: return estado || "Sin estado";
  }
}

export function colorEstadoPedido(estado) {
  switch (normalizar(estado)) {
    case "PENDIENTE": return "bg-yellow-100 text-yellow-800 border-yellow-300";
    case "PAGADO": return "bg-emerald-100 text-emerald-800 border-emerald-400";
    case "PREPARANDO": return "bg-blue-100 text-blue-800 border-blue-300";
    case "DESPACHADO": return "bg-purple-100 text-purple-800 border-purple-300";
    case "ENTREGADO": return "bg-green-100 text-green-800 border-green-300";
    case "CANCELADO": return "bg-red-100 text-red-800 border-red-300";
    default: return "bg-gray-100 text-gray-800 border-gray-300";
  }
}

// Devolución de un pedido ya cobrado (PUT /admin/pedido/{id}/devolver).
// "Cancelar" no sirve para pedidos pagados (el servidor responde 409); el
// botón "Devolver" aparece sólo cuando el pago está APROBADO.
export const MOTIVO_DEVOLUCION_MINIMO = 5;

export function puedeDevolver(pedido) {
  return normalizar(pedido?.estado_pago) === "APROBADO";
}

export function esPagoDevuelto(pedido) {
  return normalizar(pedido?.estado_pago) === "DEVUELTO";
}

// Arma el cuerpo de la devolución o devuelve { error } si el motivo no alcanza.
export function cuerpoDevolucion(motivo, devolverStock) {
  const texto = String(motivo ?? "").trim();
  if (texto.length < MOTIVO_DEVOLUCION_MINIMO) {
    return { error: `Indicá el motivo de la devolución (mínimo ${MOTIVO_DEVOLUCION_MINIMO} caracteres).` };
  }
  return { cuerpo: { motivo: texto, devolver_stock: Boolean(devolverStock) } };
}
