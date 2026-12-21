"use client";
import { useSyncExternalStore } from "react";
import { getCurrentUser } from "./api";

const EVENTO = "rapel-sesion";

function suscribir(callback) {
  if (typeof window === "undefined") return () => {};
  window.addEventListener("storage", callback);
  window.addEventListener(EVENTO, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(EVENTO, callback);
  };
}

function leer() {
  const usuario = getCurrentUser();
  return usuario ? JSON.stringify(usuario) : null;
}

// Usuario actual (o null). Se actualiza al iniciar o cerrar sesión.
export function useSesion() {
  const sesion = useSyncExternalStore(suscribir, leer, () => null);
  return sesion ? JSON.parse(sesion) : null;
}

export function avisarCambioDeSesion() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(EVENTO));
}

export function cerrarSesion() {
  if (typeof window === "undefined") return;
  for (const clave of ["token", "userRole", "userTipo", "userCustomerType", "userName", "userEmail"]) {
    window.localStorage.removeItem(clave);
  }
  avisarCambioDeSesion();
}
