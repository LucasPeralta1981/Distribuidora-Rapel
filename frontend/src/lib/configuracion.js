"use client";
import { useEffect, useState } from "react";
import { API_URL } from "./api";
import { normalizarConfiguracion, WHATSAPP_POR_DEFECTO } from "./tienda.mjs";

let pedido = null;

// GET /configuracion/publica una sola vez por carga de página. Si el backend
// todavía no tiene la ruta (404) o falla, se usan los valores por defecto.
export function cargarConfiguracionPublica() {
  if (!pedido) {
    pedido = fetch(`${API_URL}/configuracion/publica`)
      .then((respuesta) => (respuesta.ok ? respuesta.json() : null))
      .catch(() => null)
      .then(normalizarConfiguracion);
  }
  return pedido;
}

export function olvidarConfiguracionPublica() {
  pedido = null;
}

export function useConfiguracionPublica() {
  const [configuracion, setConfiguracion] = useState(WHATSAPP_POR_DEFECTO);
  useEffect(() => {
    let activo = true;
    cargarConfiguracionPublica().then((datos) => {
      if (activo) setConfiguracion(datos);
    });
    return () => {
      activo = false;
    };
  }, []);
  return configuracion;
}
