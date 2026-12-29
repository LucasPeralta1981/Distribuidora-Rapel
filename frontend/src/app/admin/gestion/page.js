"use client";
import { useCallback, useState } from "react";
import { pedidoAdmin } from "../../../lib/admin";
import { CATEGORIAS_GASTO, fechaCorta, nombreMes, pesos, porcentaje, totalProyectado, validarGasto } from "../../../lib/etapa2.mjs";
import { AvisoAdmin, EncabezadoAdmin, Tarjeta, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";

const ETIQUETA_CATEGORIA = Object.fromEntries(CATEGORIAS_GASTO);
const GASTO_VACIO = { categoria: "fijos", descripcion: "", monto: "", fecha: "", recurrente: false, hasta: "", nota: "" };
const AGRUPAR = [["estado", "Estado del cliente"], ["provincia", "Provincia"], ["tipo", "Minorista / mayorista"]];

export default function GestionPage() {
  const [rentabilidad, setRentabilidad] = useState(null);
  const [proyeccion, setProyeccion] = useState(null);
  const [gastos, setGastos] = useState([]);
  const [meses, setMeses] = useState(12);
  const [parametros, setParametros] = useState({ metodo: "tendencia", escenario_pct: 0, agrupar: "estado" });
  const [gasto, setGasto] = useState(GASTO_VACIO);
  const [editando, setEditando] = useState(null);
  const [aviso, setAviso] = useState(null);

  const cargar = useCallback(async () => {
    const consulta = new URLSearchParams({ ...parametros, escenario_pct: String(parametros.escenario_pct || 0) });
    const [r, p, g] = await Promise.all([
      pedidoAdmin(`/gestion/rentabilidad?meses=${meses}`),
      pedidoAdmin(`/gestion/proyeccion?${consulta}`),
      pedidoAdmin("/gastos/"),
    ]);
    if (r.ok) setRentabilidad(r.datos);
    else setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo calcular la rentabilidad.") });
    setProyeccion(p.ok ? p.datos : null);
    setGastos(g.ok && Array.isArray(g.datos) ? g.datos : []);
  }, [meses, parametros]);
  useCargaAdmin(cargar);

  async function guardarGasto(e) {
    e.preventDefault();
    const error = validarGasto(gasto);
    if (error) return setAviso({ tipo: "error", texto: error });
    const cuerpo = {
      categoria: gasto.categoria,
      descripcion: gasto.descripcion,
      monto: Number(gasto.monto),
      fecha: gasto.fecha,
      recurrente: Boolean(gasto.recurrente),
      hasta: gasto.recurrente && gasto.hasta ? gasto.hasta : null,
      nota: gasto.nota,
    };
    const r = await pedidoAdmin(editando ? `/gastos/${editando}` : "/gastos/", { method: editando ? "PUT" : "POST", body: JSON.stringify(cuerpo) });
    setAviso(r.ok ? { tipo: "ok", texto: editando ? "Gasto actualizado." : "Gasto cargado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo guardar el gasto.") });
    if (r.ok) {
      setGasto(GASTO_VACIO);
      setEditando(null);
      cargar();
    }
  }

  async function eliminarGasto(id) {
    if (!window.confirm("¿Eliminar este gasto?")) return;
    const r = await pedidoAdmin(`/gastos/${id}`, { method: "DELETE" });
    setAviso(r.ok ? { tipo: "ok", texto: "Gasto eliminado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo eliminar.") });
    cargar();
  }

  const total = rentabilidad?.total;
  const mesActual = rentabilidad?.meses?.[rentabilidad.meses.length - 1];
  const campo = (clave) => (e) => setGasto({ ...gasto, [clave]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin titulo="Gestión: rentabilidad, gastos y proyección" descripcion={rentabilidad?.nota}>
        <label className="text-sm text-slate-600">Período
          <select value={meses} onChange={(e) => setMeses(Number(e.target.value))} className="campo ml-2 text-sm">
            {[3, 6, 12, 24].map((m) => <option key={m} value={m}>{m} meses</option>)}
          </select>
        </label>
      </EncabezadoAdmin>
      <AvisoAdmin aviso={aviso} />

      {rentabilidad && (
        <>
          <section className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-5" aria-label="Resumen">
            <Tarjeta etiqueta={`Ventas (${meses} meses)`} valor={pesos(total.ventas)} detalle={`${total.pedidos} pedidos`} />
            <Tarjeta etiqueta="Costo de mercadería" valor={pesos(total.costo_mercaderia)} detalle={`Cobertura de costo: ${porcentaje(total.cobertura_costo_pct)}`} />
            <Tarjeta etiqueta="Gastos" valor={pesos(total.gastos)} />
            <Tarjeta etiqueta="Resultado" valor={pesos(total.resultado)} detalle={`Margen ${porcentaje(total.margen_pct)}`} destacado />
            <Tarjeta etiqueta={`Este mes (${nombreMes(mesActual?.mes)})`} valor={pesos(mesActual?.resultado)} detalle={`Ventas ${pesos(mesActual?.ventas)}`} />
          </section>
          {total.cobertura_costo_pct !== null && total.cobertura_costo_pct < 100 && (
            <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              Solo el {porcentaje(total.cobertura_costo_pct)} de lo vendido tiene costo de proveedor cargado: el resultado real es menor. Cargá costos en el Comparador.
            </p>
          )}

          <section className="tarjeta mt-6 overflow-x-auto p-4">
            <h2 className="font-bold text-slate-900">Mes a mes</h2>
            <table className="mt-3 w-full min-w-[760px] text-sm">
              <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Mes</th><th className="text-right">Pedidos</th><th className="text-right">Ventas</th><th className="text-right">Costo</th><th className="text-right">Cobertura</th><th className="text-right">Gastos</th><th className="text-right">Resultado</th><th className="text-right">Margen</th></tr></thead>
              <tbody>
                {rentabilidad.meses.map((f) => (
                  <tr key={f.mes} className="border-b border-slate-100">
                    <td className="py-1.5 font-medium">{nombreMes(f.mes)}</td>
                    <td className="text-right">{f.pedidos}</td>
                    <td className="text-right">{pesos(f.ventas)}</td>
                    <td className="text-right">{pesos(f.costo_mercaderia)}</td>
                    <td className="text-right">{porcentaje(f.cobertura_costo_pct)}</td>
                    <td className="text-right" title={Object.entries(f.gastos_por_categoria || {}).map(([k, v]) => `${ETIQUETA_CATEGORIA[k] || k}: ${pesos(v)}`).join("\n")}>{pesos(f.gastos)}</td>
                    <td className={`text-right font-semibold ${f.resultado < 0 ? "text-red-700" : "text-slate-900"}`}>{pesos(f.resultado)}</td>
                    <td className="text-right">{porcentaje(f.margen_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}

      <section className="tarjeta mt-6 p-4" aria-label="Proyección">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="font-bold text-slate-900">Proyección de ventas (próximos 3 meses)</h2>
            <p className="text-sm text-slate-500">{proyeccion?.nota}</p>
          </div>
          <div className="flex flex-wrap gap-2 text-sm">
            <select value={parametros.metodo} onChange={(e) => setParametros({ ...parametros, metodo: e.target.value })} className="campo text-sm" aria-label="Método">
              <option value="tendencia">Tendencia</option>
              <option value="promedio">Promedio 3 meses</option>
            </select>
            <label className="flex items-center gap-1">Escenario
              <input type="number" step="5" min="-90" max="500" value={parametros.escenario_pct} onChange={(e) => setParametros({ ...parametros, escenario_pct: e.target.value })} className="campo w-20 text-sm" /> %
            </label>
            <select value={parametros.agrupar} onChange={(e) => setParametros({ ...parametros, agrupar: e.target.value })} className="campo text-sm" aria-label="Agrupar por">
              {AGRUPAR.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
        </div>
        {proyeccion ? (
          <div className="mt-3 grid gap-6 lg:grid-cols-2">
            <table className="w-full text-sm">
              <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Mes</th><th className="text-right">Ventas</th><th className="text-right">Gastos fijos recurrentes</th></tr></thead>
              <tbody>
                {proyeccion.historia.map((f) => <tr key={f.mes} className="border-b border-slate-100 text-slate-500"><td className="py-1">{nombreMes(f.mes)} (real)</td><td className="text-right">{pesos(f.ventas)}</td><td></td></tr>)}
                {proyeccion.proyeccion.map((f) => <tr key={f.mes} className="border-b border-slate-100 font-semibold"><td className="py-1">{nombreMes(f.mes)} (proyectado)</td><td className="text-right">{pesos(f.ventas)}</td><td className="text-right">{pesos(f.gastos_recurrentes)}</td></tr>)}
                <tr><td className="py-1 font-bold">Total 3 meses</td><td className="text-right font-bold">{pesos(totalProyectado(proyeccion.proyeccion))}</td><td></td></tr>
              </tbody>
            </table>
            <table className="w-full text-sm">
              <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">{AGRUPAR.find(([k]) => k === proyeccion.agrupar)?.[1]}</th><th className="text-right">Participación</th>{proyeccion.proyeccion.map((f) => <th key={f.mes} className="text-right">{nombreMes(f.mes)}</th>)}</tr></thead>
              <tbody>
                {proyeccion.por_grupo.map((g) => (
                  <tr key={g.grupo} className="border-b border-slate-100">
                    <td className="py-1">{g.grupo}</td>
                    <td className="text-right">{porcentaje(g.participacion_pct)}</td>
                    {g.proyeccion.map((v, i) => <td key={i} className="text-right">{pesos(v)}</td>)}
                  </tr>
                ))}
                {!proyeccion.por_grupo.length && <tr><td colSpan={5} className="py-2 text-slate-500">Sin ventas en el período para repartir.</td></tr>}
              </tbody>
            </table>
          </div>
        ) : <p className="mt-2 text-sm text-slate-500">Sin datos de proyección todavía.</p>}
      </section>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
        <form onSubmit={guardarGasto} className="tarjeta space-y-2 p-4" aria-label="Gasto">
          <h2 className="font-bold text-slate-900">{editando ? "Editar gasto (planilla anterior)" : "Gastos anteriores"}</h2>
          <p className="rounded-lg bg-sky-50 p-2 text-xs text-sky-900">Los gastos nuevos cargalos en <a href="/admin/gastos" className="font-semibold underline">Gastos</a> (categorías, IVA, comprobante y gastos fijos). Acá quedan los cargados antes; los dos se suman en la rentabilidad.</p>
          <label className="block text-sm text-slate-700">Categoría
            <select value={gasto.categoria} onChange={campo("categoria")} className="campo mt-1 w-full">
              {CATEGORIAS_GASTO.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="block text-sm text-slate-700">Descripción<input value={gasto.descripcion} onChange={campo("descripcion")} className="campo mt-1 w-full" /></label>
          <label className="block text-sm text-slate-700">Monto<input type="number" min="0.01" step="0.01" required value={gasto.monto} onChange={campo("monto")} className="campo mt-1 w-full" /></label>
          <label className="block text-sm text-slate-700">Fecha<input type="date" required value={gasto.fecha} onChange={campo("fecha")} className="campo mt-1 w-full" /></label>
          <label className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={gasto.recurrente} onChange={campo("recurrente")} /> Se repite todos los meses</label>
          {gasto.recurrente && <label className="block text-sm text-slate-700">Hasta (opcional)<input type="date" value={gasto.hasta || ""} onChange={campo("hasta")} className="campo mt-1 w-full" /></label>}
          <label className="block text-sm text-slate-700">Nota<textarea rows={2} value={gasto.nota} onChange={campo("nota")} className="campo mt-1 w-full" /></label>
          <div className="flex gap-2">
            <button type="submit" className="btn btn-primario">{editando ? "Guardar" : "Cargar"}</button>
            {editando && <button type="button" className="btn btn-fantasma" onClick={() => { setEditando(null); setGasto(GASTO_VACIO); }}>Cancelar</button>}
          </div>
        </form>

        <section className="tarjeta overflow-x-auto p-4">
          <h2 className="font-bold text-slate-900">Gastos</h2>
          {gastos.length ? (
            <table className="mt-3 w-full min-w-[560px] text-sm">
              <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Fecha</th><th>Categoría</th><th>Descripción</th><th className="text-right">Monto</th><th></th></tr></thead>
              <tbody>
                {gastos.map((g) => (
                  <tr key={g._id} className="border-b border-slate-100">
                    <td className="py-1.5">{fechaCorta(`${g.fecha}T12:00:00`)}{g.recurrente ? <span className="block text-[11px] text-blue-700">mensual{g.hasta ? ` hasta ${fechaCorta(`${g.hasta}T12:00:00`)}` : ""}</span> : null}</td>
                    <td>{ETIQUETA_CATEGORIA[g.categoria] || g.categoria}</td>
                    <td>{g.descripcion || "—"}{g.nota ? <span className="block text-xs text-slate-500">{g.nota}</span> : null}</td>
                    <td className="text-right">{pesos(g.monto)}</td>
                    <td className="space-x-1 whitespace-nowrap text-right">
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => { setEditando(g._id); setGasto({ ...GASTO_VACIO, ...g, hasta: g.hasta || "", nota: g.nota || "", descripcion: g.descripcion || "" }); }}>Editar</button>
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => eliminarGasto(g._id)}>Eliminar</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="mt-2 text-sm text-slate-500">Todavía no cargaste gastos.</p>}
        </section>
      </div>
    </main>
  );
}
