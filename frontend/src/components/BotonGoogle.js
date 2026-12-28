"use client";
import { useEffect, useRef, useState } from "react";
import { API_URL } from "../lib/api";

// "Continuar con Google" con Google Identity Services. Solo se muestra si
// NEXT_PUBLIC_GOOGLE_CLIENT_ID está configurado; el backend valida el token.
export const GOOGLE_CLIENT_ID = (process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "").trim();
const SCRIPT_GIS = "https://accounts.google.com/gsi/client";

function cargarScript() {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) return resolve();
    let script = document.querySelector(`script[src="${SCRIPT_GIS}"]`);
    if (!script) {
      script = document.createElement("script");
      script.src = SCRIPT_GIS;
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
    script.addEventListener("load", () => resolve(), { once: true });
    script.addEventListener("error", () => reject(new Error("No se pudo cargar Google.")), { once: true });
  });
}

export default function BotonGoogle({ onSesion, onError }) {
  const contenedor = useRef(null);
  const [procesando, setProcesando] = useState(false);
  const callbacks = useRef({ onSesion, onError });

  useEffect(() => {
    callbacks.current = { onSesion, onError };
  }, [onSesion, onError]);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return undefined;
    let activo = true;

    async function recibirCredencial(respuesta) {
      setProcesando(true);
      try {
        const r = await fetch(`${API_URL}/auth/google`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ credential: respuesta.credential }),
        });
        const datos = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(datos.detail || "No se pudo ingresar con Google.");
        callbacks.current.onSesion?.(datos);
      } catch (err) {
        callbacks.current.onError?.(err.message || "No se pudo ingresar con Google.");
      } finally {
        setProcesando(false);
      }
    }

    cargarScript()
      .then(() => {
        if (!activo || !contenedor.current) return;
        window.google.accounts.id.initialize({
          client_id: GOOGLE_CLIENT_ID,
          callback: recibirCredencial,
          ux_mode: "popup",
        });
        window.google.accounts.id.renderButton(contenedor.current, {
          type: "standard",
          theme: "outline",
          size: "large",
          text: "continue_with",
          shape: "rectangular",
          locale: "es-419",
          width: Math.min(contenedor.current.offsetWidth || 320, 400),
        });
      })
      .catch(() => {
        if (activo) callbacks.current.onError?.("No se pudo cargar el ingreso con Google.");
      });

    return () => {
      activo = false;
    };
  }, []);

  if (!GOOGLE_CLIENT_ID) return null;

  return (
    <div className="mt-5">
      <div className="mb-4 flex items-center gap-3 text-xs text-gray-400">
        <span className="h-px flex-1 bg-gray-200" />o<span className="h-px flex-1 bg-gray-200" />
      </div>
      <div ref={contenedor} className="flex min-h-[44px] w-full justify-center" aria-label="Continuar con Google" />
      {procesando && <p role="status" className="mt-2 text-center text-xs text-gray-500">Ingresando con Google…</p>}
    </div>
  );
}
