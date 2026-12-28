"use client";
import { API_URL, getCurrentUser } from "./api";
import { listadoLocal, normalizarListado, rutaListado } from "./paginacion.mjs";

// Catálogo completo sólo como respaldo (backend viejo sin /productos/listado).
let catalogoRespaldo = null;

async function catalogoCompleto(headers, signal) {
  if (!catalogoRespaldo) {
    const respuesta = await fetch(`${API_URL}/productos/`, { headers, signal });
    if (!respuesta.ok) throw new Error("No se pudieron obtener los productos");
    const datos = await respuesta.json();
    catalogoRespaldo = Array.isArray(datos) ? datos : [];
  }
  return catalogoRespaldo;
}

// Pide una página del catálogo de la tienda: { items, total, pagina, hayMas, facetas }.
export async function pedirListado(estado, opciones = {}, signal) {
  const usuario = getCurrentUser();
  const headers = usuario?.token ? { Authorization: `Bearer ${usuario.token}` } : undefined;
  const respuesta = await fetch(`${API_URL}${rutaListado(estado, opciones)}`, { headers, signal });
  if (respuesta.status === 404 || respuesta.status === 405) {
    const productos = await catalogoCompleto(headers, signal);
    return normalizarListado(listadoLocal(productos, estado, opciones));
  }
  if (!respuesta.ok) throw new Error("No se pudieron obtener los productos");
  return normalizarListado(await respuesta.json());
}
