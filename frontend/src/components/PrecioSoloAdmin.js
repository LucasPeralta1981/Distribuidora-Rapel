"use client";
import { useSesion } from "../lib/sesion";
import { ETIQUETA_PRECIO_ADMIN, esRolAdmin, formatearPrecio, precioSoloAdmin } from "../lib/tienda.mjs";

export function useEsAdmin() {
  const sesion = useSesion();
  return esRolAdmin(sesion?.role);
}

// Precio de un producto "solo consulta" que ve únicamente el ADMIN. Para
// clientes y visitantes no renderiza nada (el botón "Consultar" no cambia).
export default function PrecioSoloAdmin({ producto, precioExtra = null, variante = "tarjeta", className = "" }) {
  const esAdmin = useEsAdmin();
  const precio = precioSoloAdmin(producto, esAdmin, precioExtra);
  if (precio == null) return null;

  if (variante === "sugerencia") {
    return (
      <span className={`block text-[11px] text-slate-500 ${className}`} title={ETIQUETA_PRECIO_ADMIN}>
        {formatearPrecio(precio)} <span className="text-[10px] text-slate-400">(sólo vos)</span>
      </span>
    );
  }

  const grande = variante === "detalle";
  return (
    <p className={`${grande ? "mt-1 text-sm" : "mt-0.5 text-[11px] leading-4"} text-slate-500 ${className}`} data-precio-admin>
      <span className={`font-semibold ${grande ? "text-base" : "text-[12px]"} text-slate-600`}>{formatearPrecio(precio)}</span>{" "}
      <span className={grande ? "text-xs" : "block text-[10px]"}>{ETIQUETA_PRECIO_ADMIN}</span>
    </p>
  );
}
