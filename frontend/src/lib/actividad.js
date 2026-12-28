"use client";
import { API_URL } from "./api";
import { armarEvento, banderaActiva } from "./etapa1.mjs";

// Registro de actividad propio (sin rastreadores de terceros). Solo envía si
// NEXT_PUBLIC_REGISTRO_ACTIVIDAD=1; nunca bloquea ni muestra errores.
export const ACTIVIDAD_HABILITADA = banderaActiva(process.env.NEXT_PUBLIC_REGISTRO_ACTIVIDAD);

const CLAVE_SESION = "rapel_sesion_anonima";

function idSesion() {
  try {
    let id = window.localStorage.getItem(CLAVE_SESION);
    if (!id || !/^[A-Za-z0-9_-]{8,64}$/.test(id)) {
      id = (window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`).replace(/[^A-Za-z0-9_-]/g, "");
      window.localStorage.setItem(CLAVE_SESION, id);
    }
    return id;
  } catch {
    return "";
  }
}

export function registrarActividad(tipo, datos = {}) {
  if (!ACTIVIDAD_HABILITADA || typeof window === "undefined") return;
  try {
    const evento = armarEvento(tipo, { ruta: window.location.pathname, ...datos }, idSesion());
    if (!evento) return;
    const headers = { "Content-Type": "text/plain" };
    const token = window.localStorage.getItem("token");
    if (token) headers.Authorization = `Bearer ${token}`;
    fetch(`${API_URL}/actividad`, {
      method: "POST",
      headers,
      body: JSON.stringify(evento),
      keepalive: true,
    }).catch(() => {});
  } catch {
    // El registro nunca debe afectar la navegación.
  }
}
