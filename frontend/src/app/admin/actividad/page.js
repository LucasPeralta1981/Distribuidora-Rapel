"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { esAdminLocal, faltaEnServidor, mensajeError, pedidoAdmin } from "../../../lib/admin";

const RANGOS = [7, 30, 90];

function numero(valor) {
  return Number(valor || 0).toLocaleString("es-AR");
}

export default function ActividadPage() {
  const router = useRouter();
  const [dias, setDias] = useState(30);
  const [resumen, setResumen] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!esAdminLocal()) {
      router.replace("/login");
      return undefined;
    }
    let activo = true;
    pedidoAdmin(`/actividad/resumen?dias=${dias}`).then((r) => {
      if (!activo) return;
      if (!r.ok) {
        setError(faltaEnServidor(r.status)
          ? "El servidor publicado todavía no tiene el registro de actividad (falta redesplegar el backend)."
          : mensajeError(r, "No se pudo cargar la actividad."));
        setResumen(null);
      } else {
        setError("");
        setResumen(r.datos);
      }
      setCargando(false);
    });
    return () => {
      activo = false;
    };
  }, [dias, router]);

  const totales = resumen?.totales || {};
  const tarjetas = [
    ["Visitantes únicos", totales.visitantes],
    ["Páginas vistas", totales.visita],
    ["Productos vistos", totales.vista_producto],
    ["Búsquedas", totales.busqueda],
    ["Consultas / WhatsApp", totales.consultas],
    ["Agregados al carrito", totales.agregar_carrito],
  ];

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Registro de actividad</h1>
          <p className="mt-1 text-sm text-slate-500">Visitas, productos vistos, búsquedas y consultas de la tienda. Solo lo ven los administradores; no se usan rastreadores de terceros.</p>
        </div>
        <div className="flex gap-1" role="group" aria-label="Período">
          {RANGOS.map((r) => (
            <button key={r} type="button" onClick={() => { setCargando(true); setDias(r); }} aria-pressed={dias === r}
              className={`btn btn-sm ${dias === r ? "btn-primario" : "btn-fantasma"}`}>
              {r} días
            </button>
          ))}
        </div>
      </div>

      {error && <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      {resumen && !resumen.habilitado && (
        <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          El registro está desactivado en el servidor (falta REGISTRO_ACTIVIDAD=1). Se muestran solo los datos ya guardados.
        </p>
      )}
      {cargando && <p className="mt-6 text-sm text-slate-500">Cargando…</p>}

      {resumen && (
        <>
          <section className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6" aria-label="Totales">
            {tarjetas.map(([etiqueta, valor]) => (
              <div key={etiqueta} className="tarjeta p-4">
                <p className="text-xs font-medium text-slate-500">{etiqueta}</p>
                <p className="mt-1 text-2xl font-bold text-slate-900">{numero(valor)}</p>
              </div>
            ))}
          </section>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <Ranking titulo="Productos más vistos" filas={resumen.top_productos} etiqueta={(f) => f.nombre || f.producto} detalle={(f) => f.nombre ? f.producto : ""} />
            <Ranking titulo="Búsquedas más frecuentes" filas={resumen.top_busquedas} etiqueta={(f) => f.termino} />
            <Ranking titulo="Consultas por producto" filas={resumen.consultas_por_producto} etiqueta={(f) => f.nombre || f.producto} detalle={(f) => f.nombre ? f.producto : ""} />
          </div>

          <section className="tarjeta mt-6 overflow-x-auto p-4">
            <h2 className="font-bold text-slate-900">Por día</h2>
            {resumen.por_dia?.length ? (
              <table className="mt-3 w-full min-w-[640px] text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                    <th className="py-2 pr-2">Día</th>
                    <th className="px-2 text-right">Visitantes</th>
                    <th className="px-2 text-right">Páginas</th>
                    <th className="px-2 text-right">Productos</th>
                    <th className="px-2 text-right">Búsquedas</th>
                    <th className="px-2 text-right">WhatsApp</th>
                    <th className="px-2 text-right">Consultas</th>
                    <th className="pl-2 text-right">Al carrito</th>
                  </tr>
                </thead>
                <tbody>
                  {resumen.por_dia.map((d) => (
                    <tr key={d.dia} className="border-b border-slate-100">
                      <td className="py-1.5 pr-2 font-medium">{d.dia.split("-").reverse().join("/")}</td>
                      <td className="px-2 text-right">{numero(d.visitantes)}</td>
                      <td className="px-2 text-right">{numero(d.visita)}</td>
                      <td className="px-2 text-right">{numero(d.vista_producto)}</td>
                      <td className="px-2 text-right">{numero(d.busqueda)}</td>
                      <td className="px-2 text-right">{numero(d.click_whatsapp)}</td>
                      <td className="px-2 text-right">{numero(d.consulta)}</td>
                      <td className="pl-2 text-right">{numero(d.agregar_carrito)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="mt-2 text-sm text-slate-500">Todavía no hay actividad registrada en este período.</p>
            )}
          </section>
        </>
      )}
    </main>
  );
}

function Ranking({ titulo, filas = [], etiqueta, detalle = () => "" }) {
  return (
    <section className="tarjeta p-4">
      <h2 className="font-bold text-slate-900">{titulo}</h2>
      {filas.length ? (
        <ol className="mt-3 space-y-1.5 text-sm">
          {filas.map((f, i) => (
            <li key={`${etiqueta(f)}-${i}`} className="flex items-baseline justify-between gap-3">
              <span className="min-w-0">
                <span className="mr-1.5 text-xs text-slate-400">{i + 1}.</span>
                <span className="text-slate-800">{etiqueta(f)}</span>
                {detalle(f) && <span className="ml-1.5 font-mono text-[11px] text-slate-400">{detalle(f)}</span>}
              </span>
              <span className="shrink-0 font-semibold text-slate-900">{numero(f.cantidad)}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="mt-2 text-sm text-slate-500">Sin datos todavía.</p>
      )}
    </section>
  );
}
