"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { API_URL } from "../lib/api";
import { cerrarSesion } from "../lib/sesion";
import { CLAVE_AVISO_SESION, esSesionVencida, tokenVencido } from "../lib/sesionToken.mjs";

const DESTINO = "/login?motivo=sesion-vencida";

function tieneToken(entrada, opciones) {
  const leer = (headers) => {
    if (!headers) return "";
    if (typeof Headers !== "undefined" && headers instanceof Headers) return headers.get("Authorization") || "";
    if (Array.isArray(headers)) return (headers.find(([k]) => String(k).toLowerCase() === "authorization") || [])[1] || "";
    const clave = Object.keys(headers).find((k) => k.toLowerCase() === "authorization");
    return clave ? headers[clave] : "";
  };
  const valor = leer(opciones?.headers) || (typeof Request !== "undefined" && entrada instanceof Request ? leer(entrada.headers) : "");
  return /^bearer\s+\S+/i.test(String(valor));
}

// En el panel: si el token venció o la API responde 401 a un pedido autenticado,
// cierra la sesión y manda a /login con el aviso "Tu sesión venció, ingresá de nuevo".
export default function GuardiaSesionAdmin() {
  const router = useRouter();

  useEffect(() => {
    let redirigiendo = false;
    const salir = () => {
      if (redirigiendo) return;
      redirigiendo = true;
      // Aviso de respaldo por si otra pantalla redirige a /login sin el parámetro.
      try { window.sessionStorage.setItem(CLAVE_AVISO_SESION, "1"); } catch { /* sin sessionStorage */ }
      cerrarSesion();
      router.replace(DESTINO);
    };

    const token = window.localStorage.getItem("token");
    if (token && tokenVencido(token)) {
      salir();
      return undefined;
    }

    const fetchOriginal = window.fetch;
    const fetchVigilado = async (entrada, opciones) => {
      const respuesta = await fetchOriginal(entrada, opciones);
      const url = typeof entrada === "string" ? entrada : entrada?.url || String(entrada);
      if (esSesionVencida({ status: respuesta.status, url, apiUrl: API_URL, conToken: tieneToken(entrada, opciones) })) {
        salir();
      }
      return respuesta;
    };
    window.fetch = fetchVigilado;
    return () => {
      if (window.fetch === fetchVigilado) window.fetch = fetchOriginal;
    };
  }, [router]);

  return null;
}
