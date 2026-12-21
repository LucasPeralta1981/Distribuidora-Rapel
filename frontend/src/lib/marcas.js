import { normalizarTexto } from "./catalogo.mjs";

// Marcas representadas. `logo` sólo cuando tenemos el archivo real
// (no se inventan logos): YPF y Valvoline se muestran como texto.
export const MARCAS = [
  { nombre: "EMTOP", logo: "/marcas/emtop.webp", ancho: 707, alto: 120, rubro: "Herramientas" },
  { nombre: "Dunlop", logo: "/marcas/dunlop.webp", ancho: 427, alto: 69, rubro: "Neumáticos" },
  { nombre: "Falken", logo: "/marcas/falken.webp", ancho: 312, alto: 62, rubro: "Neumáticos" },
  { nombre: "Chaoyang", logo: "/marcas/chaoyang.webp", ancho: 640, alto: 91, rubro: "Neumáticos" },
  { nombre: "Corven", logo: "/marcas/corven.webp", ancho: 351, alto: 83, rubro: "Neumáticos" },
  { nombre: "Shell", logo: "/marcas/shell.webp", ancho: 80, alto: 72, rubro: "Lubricantes" },
  { nombre: "YPF", logo: null, rubro: "Lubricantes" },
  { nombre: "Valvoline", logo: null, rubro: "Lubricantes" },
];

export function buscarMarca(nombre) {
  const clave = normalizarTexto(nombre).trim();
  if (!clave) return null;
  return MARCAS.find((marca) => normalizarTexto(marca.nombre) === clave) || null;
}
