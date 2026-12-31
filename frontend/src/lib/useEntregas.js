"use client";
import { useEffect, useState } from "react";
import { API_URL } from "./api";
import { FERIADOS_NACIONALES, feriadosDesdeRespuesta } from "./entregas.mjs";

let pedido = null;

// Feriados (nacionales + los extra cargados en el panel) una vez por carga de
// página. Si el backend todavía no tiene la ruta, quedan los nacionales.
function cargarFeriados() {
  if (!pedido) {
    pedido = fetch(`${API_URL}/logistica/publica`)
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null)
      .then(feriadosDesdeRespuesta);
  }
  return pedido;
}

// { ahora, feriados } para calcularEntrega; "ahora" se actualiza cada minuto
// (así el "Pedí antes de las 12 h" cambia solo al pasar la hora de corte).
export function useOpcionesEntrega() {
  const [feriados, setFeriados] = useState(FERIADOS_NACIONALES);
  const [ahora, setAhora] = useState(() => new Date());
  useEffect(() => {
    let activo = true;
    cargarFeriados().then((lista) => {
      if (activo) setFeriados(lista);
    });
    const reloj = setInterval(() => setAhora(new Date()), 60_000);
    return () => {
      activo = false;
      clearInterval(reloj);
    };
  }, []);
  return { ahora, feriados };
}
