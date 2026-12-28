import { tokenVencido } from "./sesionToken.mjs";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function getCurrentUser() {
  if (typeof window === "undefined") {
    return null;
  }

  const token = window.localStorage.getItem("token");
  const email = window.localStorage.getItem("userEmail");

  // Un token vencido cuenta como "sin sesión": así no se muestra al usuario
  // como logueado con una credencial que el servidor ya rechaza.
  if (!token || !email || tokenVencido(token)) {
    return null;
  }

  return {
    token,
    email,
    name: window.localStorage.getItem("userName") || "",
    role:
      window.localStorage.getItem("userRole") ||
      window.localStorage.getItem("userTipo") ||
      "",
    type: window.localStorage.getItem("userCustomerType") || "B2C",
  };
}

export async function authFetch(url, options = {}) {
  const user = getCurrentUser();

  if (!user) {
    throw new Error("Tu sesión no está activa. Iniciá sesión para continuar.");
  }

  const headers = new Headers(options.headers || {});
  headers.set("Authorization", "Bearer " + user.token);

  return fetch(url, { ...options, headers });
}
