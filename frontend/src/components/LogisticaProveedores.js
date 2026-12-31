"use client";
import { useCallback, useEffect, useState } from "react";
import { pedidoAdmin } from "../lib/admin";
import { calcularEntrega, feriadosDesdeRespuesta } from "../lib/entregas.mjs";
import { PLAZOS_ENTREGA, cuerpoLogistica, numeroPesos, proveedorLogisticaVacio } from "../lib/disponibilidad.mjs";
import { formatearPrecio } from "../lib/tienda.mjs";
import { errorAdmin } from "./PanelAdmin";

// Panel → Proveedores: plazos de entrega que ve el cliente y flete por bulto
// (interno). Mientras no se guarde, se muestran los valores iniciales.
export default function LogisticaProveedores() {
  const [estado, setEstado] = useState({ cargando: true });
  const [filas, setFilas] = useState([]);
  const [feriados, setFeriados] = useState("");
  const [nuevo, setNuevo] = useState("");
  const [aviso, setAviso] = useState(null);
  const [guardando, setGuardando] = useState(false);
  const [ahora, setAhora] = useState(() => new Date());

  const cargar = useCallback(async () => {
    const r = await pedidoAdmin("/logistica/admin");
    if (!r.ok) {
      setEstado({ cargando: false, error: errorAdmin(r, "No se pudo cargar la logística.") });
      return;
    }
    setEstado({ cargando: false, datos: r.datos });
    setFilas((r.datos.proveedores || []).map((p) => ({ ...p, alias: (p.alias || []).join(", ") })));
    setFeriados((r.datos.feriados_extra || []).join("\n"));
  }, []);

  useEffect(() => {
    const id = window.setTimeout(cargar, 0);
    const reloj = window.setInterval(() => setAhora(new Date()), 60_000);
    return () => {
      window.clearTimeout(id);
      window.clearInterval(reloj);
    };
  }, [cargar]);

  const cambiar = (indice, campo) => (e) => {
    const valor = e.target.value;
    setFilas((lista) => lista.map((f, i) => (i === indice ? { ...f, [campo]: valor } : f)));
  };

  function agregar(nombre) {
    const limpio = String(nombre || "").trim();
    if (!limpio) return;
    if (filas.some((f) => String(f.proveedor).trim().toLowerCase() === limpio.toLowerCase())) {
      setAviso({ tipo: "error", texto: `${limpio} ya está en la lista.` });
      return;
    }
    setFilas((lista) => [...lista, proveedorLogisticaVacio(limpio)]);
    setNuevo("");
  }

  function quitar(indice) {
    const fila = filas[indice];
    if (!window.confirm(`¿Quitar ${fila.proveedor || "este proveedor"}? Sus productos sin stock propio dejan de mostrar plazo (se coordina por WhatsApp).`)) return;
    setFilas((lista) => lista.filter((_, i) => i !== indice));
  }

  async function guardar() {
    setAviso(null);
    const { error, cuerpo } = cuerpoLogistica(filas, feriados);
    if (error) {
      setAviso({ tipo: "error", texto: error });
      return;
    }
    setGuardando(true);
    const r = await pedidoAdmin("/logistica/admin", { method: "PUT", body: JSON.stringify(cuerpo) });
    setGuardando(false);
    if (!r.ok) {
      setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo guardar.") });
      return;
    }
    setAviso({ tipo: "ok", texto: "Plazos y fletes guardados. La tienda ya muestra los plazos nuevos." });
    cargar();
  }

  const datos = estado.datos;
  const listaFeriados = feriadosDesdeRespuesta({ feriados: [...(datos?.feriados_nacionales || []), ...feriados.split(/[\s,;]+/)] });
  const sinConfigurar = (datos?.proveedores_productos || []).filter(
    (p) => !p.configurado && !filas.some((f) => String(f.proveedor).trim().toLowerCase() === String(p.valor).toLowerCase()),
  );

  return (
    <section className="tarjeta mt-6 p-4" aria-labelledby="titulo-logistica">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="titulo-logistica" className="font-bold text-slate-900">Plazos de entrega y flete por proveedor</h2>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">
            Lo que tiene stock propio siempre se muestra como <strong>entrega inmediata</strong>. Para lo demás, la tienda calcula el plazo con la hora de Argentina
            (de lunes a sábado, sin domingos ni feriados). El <strong>flete por bulto es interno</strong>: nunca lo ve el cliente; aparece en Pedir a proveedor para sumarlo al costo.
          </p>
        </div>
        <button type="button" onClick={guardar} disabled={guardando || estado.cargando || !datos} className="btn btn-primario btn-sm">{guardando ? "Guardando…" : "Guardar plazos"}</button>
      </div>

      {estado.cargando && <p className="mt-3 text-sm text-slate-500">Cargando…</p>}
      {estado.error && <p role="alert" className="mt-3 text-sm text-red-700">{estado.error}</p>}
      {datos && !datos.guardada && (
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Estos son los valores iniciales (Impotools, Pichetto, Icepar y Castelli). La tienda ya los usa; tocá «Guardar plazos» cuando cambies algo.
        </p>
      )}
      {aviso && (
        <p role={aviso.tipo === "error" ? "alert" : "status"} className={`mt-3 rounded-lg border px-3 py-2 text-sm ${aviso.tipo === "error" ? "border-red-200 bg-red-50 text-red-800" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`}>
          {aviso.texto}
        </p>
      )}

      {datos && (
        <>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[980px] text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                  <th className="py-2 pr-2">Proveedor (como figura en los productos)</th>
                  <th className="pr-2">Ciudad</th>
                  <th className="pr-2">Pedir hasta</th>
                  <th className="pr-2">Plazo</th>
                  <th className="pr-2">Texto para el cliente</th>
                  <th className="pr-2">Flete por bulto <span className="font-normal">(interno)</span></th>
                  <th className="pr-2">Así lo ve el cliente ahora</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {filas.map((f, i) => {
                  const vista = calcularEntrega({ plazo: f.plazo, hora_corte: f.hora_corte, texto: f.texto_cliente }, { ahora, feriados: listaFeriados });
                  return (
                    <tr key={i} className="border-b border-slate-100 align-top">
                      <td className="py-2 pr-2">
                        <input value={f.proveedor} onChange={cambiar(i, "proveedor")} aria-label="Proveedor" className="campo h-9 min-h-0 w-full text-sm" />
                        <input value={f.alias} onChange={cambiar(i, "alias")} aria-label="Otros nombres" placeholder="Otros nombres, separados por coma" className="campo mt-1 h-8 min-h-0 w-full text-xs" />
                      </td>
                      <td className="py-2 pr-2"><input value={f.ciudad} onChange={cambiar(i, "ciudad")} aria-label="Ciudad" className="campo h-9 min-h-0 w-32 text-sm" /></td>
                      <td className="py-2 pr-2">
                        <input type="time" value={f.hora_corte} onChange={cambiar(i, "hora_corte")} aria-label="Hora de corte" className="campo h-9 min-h-0 w-28 text-sm" />
                        <p className="mt-0.5 text-[11px] text-slate-400">Vacío = a cualquier hora</p>
                      </td>
                      <td className="py-2 pr-2">
                        <select value={f.plazo} onChange={cambiar(i, "plazo")} aria-label="Plazo" className="campo h-9 min-h-0 w-36 py-1 text-sm">
                          {PLAZOS_ENTREGA.map((p) => <option key={p.valor} value={p.valor}>{p.texto}</option>)}
                        </select>
                      </td>
                      <td className="py-2 pr-2"><input value={f.texto_cliente} onChange={cambiar(i, "texto_cliente")} aria-label="Texto para el cliente" placeholder="Ej.: a la tarde (aprox. 17 h)" className="campo h-9 min-h-0 w-48 text-sm" /></td>
                      <td className="py-2 pr-2">
                        <input inputMode="numeric" value={f.flete_bulto} onChange={cambiar(i, "flete_bulto")} aria-label="Flete por bulto" className="campo h-9 min-h-0 w-28 text-sm" />
                        {numeroPesos(f.flete_bulto) > 0 && <p className="mt-0.5 text-[11px] text-slate-400">{formatearPrecio(numeroPesos(f.flete_bulto))}</p>}
                      </td>
                      <td className="py-2 pr-2 text-xs text-slate-700">
                        {vista ? <><strong>{vista.titulo}</strong><br />{vista.tipo !== "inmediato" && vista.detalle}</> : "—"}
                      </td>
                      <td className="py-2 text-right"><button type="button" onClick={() => quitar(i)} className="btn btn-fantasma btn-sm">Quitar</button></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
            <input list="proveedores-sin-plazo" value={nuevo} onChange={(e) => setNuevo(e.target.value)} placeholder="Sumar otro proveedor" className="campo h-9 min-h-0 w-64 text-sm" aria-label="Sumar otro proveedor" />
            <datalist id="proveedores-sin-plazo">
              {sinConfigurar.map((p) => <option key={p.valor} value={p.valor}>{`${p.cantidad} productos`}</option>)}
            </datalist>
            <button type="button" onClick={() => agregar(nuevo)} disabled={!nuevo.trim()} className="btn btn-secundario btn-sm">Sumar</button>
            {sinConfigurar.length > 0 && (
              <span className="text-xs text-slate-500">
                Sin plazo cargado: {sinConfigurar.slice(0, 6).map((p) => `${p.valor} (${p.cantidad})`).join(", ")}{sinConfigurar.length > 6 ? "…" : ""}. Sus productos sin stock se coordinan por WhatsApp.
              </span>
            )}
          </div>

          <details className="mt-3 text-sm">
            <summary className="cursor-pointer text-slate-700">Feriados y días sin entregas extra</summary>
            <p className="mt-1 text-xs text-slate-500">Los feriados nacionales ya están cargados. Sumá acá puentes u otros días sin entregas, uno por línea (AAAA-MM-DD).</p>
            <textarea value={feriados} onChange={(e) => setFeriados(e.target.value)} rows={3} className="campo mt-1 w-64 font-mono text-xs" aria-label="Feriados extra" placeholder="2027-11-19" />
          </details>
          <p className="mt-2 text-xs text-slate-500">Para un producto puntual (ej.: un lubricante de Castelli que está en Tandil) cambiá su plazo en Productos → Editar → «Plazo de entrega de este producto».</p>
        </>
      )}
    </section>
  );
}
