"use client";
import { useEffect, useState } from "react";
import { API_URL, authFetch } from "./api";
import { unidadesCarrito } from "./sesionToken.mjs";

const EVENTO = "rapel-carrito";

// Avisa que el carrito cambió. Si se pasa el carrito actualizado, el globito
// se actualiza al instante; si no, el encabezado lo vuelve a pedir al servidor.
export function avisarCambioCarrito(carrito) {
  if (typeof window === "undefined") return;
  const detalle = carrito && Array.isArray(carrito.items) ? { unidades: unidadesCarrito(carrito) } : {};
  window.dispatchEvent(new CustomEvent(EVENTO, { detail: detalle }));
}

// Total de unidades del carrito del usuario logueado (el carrito vive en el servidor
// y requiere sesión; sin sesión devuelve 0).
export function useUnidadesCarrito(email) {
  const [estado, setEstado] = useState({ email: "", unidades: 0 });

  useEffect(() => {
    if (!email) return undefined;
    let vigente = true;
    let controlador = null;

    const pedir = () => {
      controlador?.abort();
      controlador = new AbortController();
      authFetch(`${API_URL}/carrito/${encodeURIComponent(email)}`, { signal: controlador.signal })
        .then((respuesta) => (respuesta.ok ? respuesta.json() : null))
        .then((datos) => {
          if (vigente && datos) setEstado({ email, unidades: unidadesCarrito(datos) });
        })
        .catch(() => { /* sin conexión o sesión: se deja el último valor */ });
    };

    const alCambiar = (evento) => {
      const unidades = evento?.detail?.unidades;
      if (Number.isInteger(unidades)) setEstado({ email, unidades });
      else pedir();
    };
    const alVolver = () => {
      if (document.visibilityState === "visible") pedir();
    };

    pedir();
    window.addEventListener(EVENTO, alCambiar);
    document.addEventListener("visibilitychange", alVolver);
    return () => {
      vigente = false;
      controlador?.abort();
      window.removeEventListener(EVENTO, alCambiar);
      document.removeEventListener("visibilitychange", alVolver);
    };
  }, [email]);

  return email && estado.email === email ? estado.unidades : 0;
}
