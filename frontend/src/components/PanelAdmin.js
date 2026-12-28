"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { esAdminLocal, faltaEnServidor, mensajeError } from "../lib/admin";

// Protege la página (solo admin) y corre la carga inicial fuera del render.
export function useCargaAdmin(cargar) {
  const router = useRouter();
  useEffect(() => {
    if (!esAdminLocal()) {
      router.replace("/login");
      return undefined;
    }
    const id = window.setTimeout(cargar, 0);
    return () => window.clearTimeout(id);
  }, [cargar, router]);
}

// Texto de error amable, avisando si al backend publicado le falta la función.
export function errorAdmin(resultado, porDefecto) {
  if (faltaEnServidor(resultado?.status)) {
    return "El servidor publicado todavía no tiene esta función (falta redesplegar el backend).";
  }
  return mensajeError(resultado, porDefecto);
}

export function EncabezadoAdmin({ titulo, descripcion, children }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">{titulo}</h1>
        {descripcion && <p className="mt-1 max-w-3xl text-sm text-slate-500">{descripcion}</p>}
      </div>
      {children}
    </div>
  );
}

export function AvisoAdmin({ aviso }) {
  if (!aviso?.texto) return null;
  const error = aviso.tipo === "error";
  return (
    <p
      role={error ? "alert" : "status"}
      className={`mt-4 rounded-lg border px-3 py-2 text-sm ${error ? "border-red-200 bg-red-50 text-red-800" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`}
    >
      {aviso.texto}
    </p>
  );
}

export function Tarjeta({ etiqueta, valor, detalle, destacado }) {
  return (
    <div className={`tarjeta p-4 ${destacado ? "ring-2 ring-emerald-400" : ""}`}>
      <p className="text-xs font-medium text-slate-500">{etiqueta}</p>
      <p className="mt-1 text-xl font-bold text-slate-900">{valor}</p>
      {detalle && <p className="mt-0.5 text-xs text-slate-500">{detalle}</p>}
    </div>
  );
}
