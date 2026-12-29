"use client";
import Link from "next/link";
import { useEffect } from "react";

// Aviso flotante breve (ej.: "Se agregó al carrito").
export default function Aviso({ aviso, onCerrar }) {
  useEffect(() => {
    if (!aviso) return undefined;
    const id = window.setTimeout(() => onCerrar?.(), aviso.tipo === "error" ? 7000 : 4500);
    return () => window.clearTimeout(id);
  }, [aviso, onCerrar]);

  if (!aviso) return null;
  const error = aviso.tipo === "error";
  return (
    <div
      role={error ? "alert" : "status"}
      className={`no-imprimir fixed inset-x-4 bottom-24 z-50 mx-auto flex max-w-md items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-lg sm:bottom-8 sm:left-6 sm:right-auto sm:mx-0 ${error ? "border-red-200 bg-red-50 text-red-800" : "border-emerald-200 bg-white text-slate-800"}`}
    >
      <div className="flex-1">
        <p>{aviso.texto}</p>
        {aviso.enlace && (
          <Link href={aviso.enlace.href} className="mt-1 inline-block font-semibold text-[#243f8c] hover:underline">
            {aviso.enlace.texto}
          </Link>
        )}
      </div>
      <button type="button" onClick={onCerrar} aria-label="Cerrar aviso" className="text-slate-400 hover:text-slate-700">✕</button>
    </div>
  );
}
