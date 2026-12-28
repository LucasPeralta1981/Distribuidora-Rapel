import { normalizarTexto } from "./catalogo.mjs";

// Rubros donde el comprador elige primero la marca (refinería, fabricante):
// arriba del listado se muestra una sola fila de marcas. En el resto
// (Repuestos tiene cientos de marcas) queda el filtro de la barra lateral.
export const RUBROS_CON_FILA_MARCAS = ["Lubricantes", "Grasas", "Refrigerantes", "Neumáticos", "Urea AdBlue"];

// Marcas que no ayudan a elegir.
const SIN_MARCA = new Set(["", "generico", "sin marca", "string", "otro", "otros", "varios"]);

const MAXIMO_EN_FILA = 12;

export function rubroConFilaMarcas(categoria) {
  const clave = normalizarTexto(categoria).trim();
  return Boolean(clave) && RUBROS_CON_FILA_MARCAS.some((rubro) => normalizarTexto(rubro) === clave);
}

export function mismaMarca(a, b) {
  return normalizarTexto(a).trim() === normalizarTexto(b).trim();
}

// Marcas para la fila: sólo las que tienen productos, de más a menos productos.
// Devuelve null cuando no conviene mostrar la fila (rubro sin fila, una sola
// marca o demasiadas), y entonces la página deja el filtro de siempre.
export function marcasParaFila(categoria, marcas, marcaElegida = "") {
  if (!rubroConFilaMarcas(categoria)) return null;
  const lista = (Array.isArray(marcas) ? marcas : [])
    .filter((m) => m && Number(m.cantidad) > 0 && !SIN_MARCA.has(normalizarTexto(m.valor).trim()))
    .map((m) => ({ valor: String(m.valor).trim(), cantidad: Number(m.cantidad) }))
    .sort((a, b) => b.cantidad - a.cantidad || normalizarTexto(a.valor).localeCompare(normalizarTexto(b.valor)));
  // Un enlace viejo con una marca que ya no está en el rubro: se muestra igual
  // para que el comprador vea qué está filtrando y pueda volver a "Todas".
  if (marcaElegida && !lista.some((m) => mismaMarca(m.valor, marcaElegida))) {
    lista.push({ valor: marcaElegida, cantidad: 0 });
  }
  if (lista.length < 2 && !marcaElegida) return null;
  if (lista.length > MAXIMO_EN_FILA) return null;
  return lista;
}
