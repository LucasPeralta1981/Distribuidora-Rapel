"use client";
import { API_URL } from "./api";

// Pedido autenticado del panel. Devuelve { ok, status, datos }.
export async function pedidoAdmin(ruta, opciones = {}) {
  const token = typeof window !== "undefined" ? window.localStorage.getItem("token") || "" : "";
  const headers = new Headers(opciones.headers || {});
  headers.set("Authorization", `Bearer ${token}`);
  if (opciones.body && !(opciones.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let respuesta;
  try {
    // Sin caché del navegador: el panel siempre muestra lo último guardado.
    respuesta = await fetch(`${API_URL}${ruta}`, { cache: "no-store", ...opciones, headers });
  } catch {
    return { ok: false, status: 0, datos: { detail: "No se pudo conectar con el servidor." } };
  }
  const datos = await respuesta.json().catch(() => ({}));
  return { ok: respuesta.ok, status: respuesta.status, datos };
}

// 404/405: el backend publicado todavía no tiene esta función (falta redesplegar).
export function faltaEnServidor(status) {
  return status === 404 || status === 405;
}

export function mensajeError(resultado, porDefecto = "No se pudo completar la operación.") {
  const detalle = resultado?.datos?.detail;
  if (Array.isArray(detalle)) return detalle.map((d) => d.msg).join(". ");
  return detalle || porDefecto;
}

export function esAdminLocal() {
  if (typeof window === "undefined") return false;
  const rol = window.localStorage.getItem("userRole") || window.localStorage.getItem("userTipo") || "";
  return rol.toUpperCase() === "ADMIN";
}

// Descarga un archivo autenticado del panel (PDF, CSV). Devuelve "" o el error.
export async function descargarAdmin(ruta, nombre) {
  const token = typeof window !== "undefined" ? window.localStorage.getItem("token") || "" : "";
  let respuesta;
  try {
    respuesta = await fetch(`${API_URL}${ruta}`, { cache: "no-store", headers: { Authorization: `Bearer ${token}` } });
  } catch {
    return "No se pudo conectar con el servidor.";
  }
  if (!respuesta.ok) {
    const datos = await respuesta.json().catch(() => ({}));
    return mensajeError({ datos }, "No se pudo descargar el archivo.");
  }
  const url = URL.createObjectURL(await respuesta.blob());
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  return "";
}
