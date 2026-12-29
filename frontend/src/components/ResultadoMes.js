"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { pedidoAdmin } from "../lib/admin";
import { pesos } from "../lib/cuentaCorriente.mjs";
import { nombreMesLargo } from "../lib/gastos.mjs";

// Resultado estimado del mes en el Resumen: ventas − costo de mercadería − gastos.
export default function ResultadoMes() {
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let vigente = true;
    pedidoAdmin("/gastos-empresa/resultado-mes").then((r) => {
      if (!vigente) return;
      if (r.ok) setDatos(r.datos);
      else setError(r.status === 404 ? "" : "No se pudo calcular el resultado del mes.");
    });
    return () => { vigente = false; };
  }, []);

  if (!datos) return error ? <p className="mb-6 text-sm text-amber-700">{error}</p> : null;
  const positivo = Number(datos.resultado_estimado) >= 0;
  const cobertura = datos.cobertura_costo_pct;
  return (
    <section aria-labelledby="titulo-resultado" className="mb-8 rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="titulo-resultado" className="text-xl font-bold text-slate-900">Resultado estimado de <span className="capitalize">{nombreMesLargo(datos.mes)}</span></h2>
        <Link href="/admin/gastos" className="text-sm font-semibold text-[#243f8c] hover:underline">Cargar gastos →</Link>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
        <span><span className="block text-xs text-slate-500">Ventas del mes</span><strong className="text-lg">{pesos(datos.ventas)}</strong></span>
        <span className="text-slate-400">−</span>
        <span><span className="block text-xs text-slate-500">Costo de mercadería</span><strong className="text-lg">{pesos(datos.costo_mercaderia)}</strong></span>
        <span className="text-slate-400">−</span>
        <span><span className="block text-xs text-slate-500">Gastos</span><strong className="text-lg">{pesos(datos.gastos)}</strong></span>
        <span className="text-slate-400">=</span>
        <span><span className="block text-xs text-slate-500">Resultado estimado</span><strong className={`text-2xl ${positivo ? "text-emerald-700" : "text-red-700"}`}>{pesos(datos.resultado_estimado)}</strong></span>
      </div>
      <p className="mt-2 text-xs text-slate-500">
        Es una estimación, no un balance: {datos.pedidos} pedido(s) no cancelados, con IVA{Number(datos.envios_cobrados) > 0 ? ` (incluye ${pesos(datos.envios_cobrados)} de envíos cobrados)` : ""}.
        {cobertura == null ? " Sin costos cargados para lo vendido." : cobertura < 100 ? ` Hay costo cargado para el ${cobertura}% de lo vendido: el resto no se descuenta.` : ""}
        {Number(datos.iva_credito_fiscal_gastos) > 0 ? ` IVA crédito fiscal de gastos: ${pesos(datos.iva_credito_fiscal_gastos)}.` : ""}
      </p>
    </section>
  );
}
