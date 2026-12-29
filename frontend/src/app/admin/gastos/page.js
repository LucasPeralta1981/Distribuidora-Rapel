"use client";
import { useCallback, useState } from "react";
import { descargarAdmin, pedidoAdmin } from "../../../lib/admin";
import { GASTO_VACIO, cuerpoGasto, formularioDesde, ivaContenido, mesActual, moverMes, nombreMesLargo, primerDiaDe } from "../../../lib/gastos.mjs";
import { pesos } from "../../../lib/cuentaCorriente.mjs";
import { AvisoAdmin, EncabezadoAdmin, Tarjeta, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";

const fechaCorta = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "—");

export default function GastosPage() {
  const [mes, setMes] = useState(mesActual());
  const [datos, setDatos] = useState(null);
  const [verBajas, setVerBajas] = useState(false);
  const [form, setForm] = useState({ ...GASTO_VACIO });
  const [editando, setEditando] = useState(null);
  const [aviso, setAviso] = useState(null);
  const [ocupado, setOcupado] = useState("");
  const [verCategorias, setVerCategorias] = useState(false);

  const cargar = useCallback(async (mesPedido = mes, bajas = verBajas) => {
    const r = await pedidoAdmin(`/gastos-empresa/?mes=${mesPedido}&incluir_bajas=${bajas}`);
    if (!r.ok) { setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudieron cargar los gastos.") }); return; }
    setDatos(r.datos);
    if (r.datos.generados) setAviso({ tipo: "ok", texto: `Se cargaron ${r.datos.generados} gasto(s) fijo(s) del mes.` });
  }, [mes, verBajas]);
  useCargaAdmin(cargar);

  const categorias = datos?.categorias || [];
  const activas = categorias.filter((c) => c.activa);
  const nombreCategoria = (id) => categorias.find((c) => c.id === id)?.nombre || id;
  const medios = datos?.medios_pago || [];
  const nombreMedio = (id) => medios.find((m) => m.id === id)?.nombre || id || "—";
  const resumen = datos?.resumen || { total: 0, iva_credito_fiscal: 0, neto: 0, cantidad: 0, por_categoria: [] };

  function irAMes(nuevo) {
    setMes(nuevo);
    cargar(nuevo, verBajas);
  }

  function limpiar() {
    setForm({ ...GASTO_VACIO, fecha: primerDiaDe(mes) });
    setEditando(null);
  }

  async function guardar(e) {
    e.preventDefault();
    const armado = cuerpoGasto({ ...form, fecha: form.fecha || primerDiaDe(mes) });
    if (armado.error) { setAviso({ tipo: "error", texto: armado.error }); return; }
    setOcupado("guardar");
    let cuerpo = armado.cuerpo;
    if (editando) {
      cuerpo = { ...cuerpo };
      if (cuerpo.iva === null) { delete cuerpo.iva; cuerpo.quitar_iva = true; }
      if (!cuerpo.comprobante) { delete cuerpo.comprobante; cuerpo.quitar_comprobante = true; }
      if (editando.origen_fijo_id) delete cuerpo.fijo_mensual;
    }
    const r = await pedidoAdmin(editando ? `/gastos-empresa/${editando._id}` : "/gastos-empresa/", { method: editando ? "PUT" : "POST", body: JSON.stringify(cuerpo) });
    setOcupado("");
    if (!r.ok) { setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo guardar el gasto.") }); return; }
    setAviso({ tipo: "ok", texto: editando ? "Gasto actualizado." : `Gasto cargado${cuerpo.fijo_mensual ? " (se repite todos los meses)" : ""}.` });
    const mesGasto = cuerpo.fecha.slice(0, 7);
    limpiar();
    if (mesGasto !== mes) setMes(mesGasto);
    cargar(mesGasto, verBajas);
  }

  async function subirComprobante(archivo) {
    if (!archivo) return;
    setOcupado("subir");
    const formulario = new FormData();
    formulario.append("archivo", archivo);
    const r = await pedidoAdmin("/gastos-empresa/comprobante", { method: "POST", body: formulario });
    setOcupado("");
    if (!r.ok) { setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo subir el comprobante.") }); return; }
    setForm((f) => ({ ...f, comprobante: { url: r.datos.url, tipo: r.datos.tipo, nombre: r.datos.nombre } }));
  }

  async function baja(gasto) {
    const motivo = window.prompt(`¿Dar de baja el gasto de ${pesos(gasto.importe_total)} (${gasto.proveedor || nombreCategoria(gasto.categoria)})? No se borra: queda en el historial. Motivo (opcional):`, "");
    if (motivo === null) return;
    const r = await pedidoAdmin(`/gastos-empresa/${gasto._id}?motivo=${encodeURIComponent(motivo)}`, { method: "DELETE" });
    setAviso(r.ok ? { tipo: "ok", texto: `Gasto dado de baja.${gasto.fijo_mensual ? " Como era fijo, deja de repetirse." : ""}` } : { tipo: "error", texto: errorAdmin(r, "No se pudo dar de baja.") });
    cargar();
  }

  async function reactivar(gasto) {
    const r = await pedidoAdmin(`/gastos-empresa/${gasto._id}/reactivar`, { method: "POST" });
    setAviso(r.ok ? { tipo: "ok", texto: "Gasto reactivado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo reactivar.") });
    cargar();
  }

  async function generar() {
    const r = await pedidoAdmin(`/gastos-empresa/generar-fijos?mes=${mes}`, { method: "POST" });
    setAviso(r.ok ? { tipo: "ok", texto: r.datos.generados ? `Se cargaron ${r.datos.generados} gasto(s) fijo(s).` : "Los gastos fijos ya estaban cargados." } : { tipo: "error", texto: errorAdmin(r, "No se pudieron generar.") });
    cargar();
  }

  async function exportar() {
    const fallo = await descargarAdmin(`/gastos-empresa/exportar?mes=${mes}`, `gastos-${mes}.csv`);
    if (fallo) setAviso({ tipo: "error", texto: fallo });
  }

  const campo = (clave) => (e) => setForm({ ...form, [clave]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin titulo="Gastos" descripcion="Cargá los gastos de la empresa (internet, celular, fletes, combustible, publicidad, capacitación, IA…). Los marcados como fijos se repiten solos cada mes. El IVA discriminado suma como crédito fiscal.">
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn btn-fantasma btn-sm" onClick={() => irAMes(moverMes(mes, -1))} aria-label="Mes anterior">◀</button>
          <span className="min-w-36 text-center font-semibold capitalize text-slate-900">{nombreMesLargo(mes)}</span>
          <button type="button" className="btn btn-fantasma btn-sm" onClick={() => irAMes(moverMes(mes, 1))} aria-label="Mes siguiente">▶</button>
        </div>
      </EncabezadoAdmin>
      <AvisoAdmin aviso={aviso} />

      <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tarjeta etiqueta="Total del mes" valor={pesos(resumen.total)} detalle={`${resumen.cantidad} gasto(s)`} />
        <Tarjeta etiqueta="IVA crédito fiscal" valor={pesos(resumen.iva_credito_fiscal)} detalle="De los gastos con IVA discriminado" />
        <Tarjeta etiqueta="Neto sin IVA" valor={pesos(resumen.neto)} />
        <div className="tarjeta flex flex-col justify-center gap-2 p-4">
          <button type="button" onClick={exportar} className="btn btn-secundario btn-sm">Exportar para el contador (CSV)</button>
          <button type="button" onClick={generar} className="btn btn-fantasma btn-sm">Cargar gastos fijos del mes</button>
        </div>
      </div>

      {resumen.por_categoria.length > 0 && (
        <section className="tarjeta mt-4 p-4">
          <h2 className="mb-2 font-semibold text-slate-900">Por categoría</h2>
          <ul className="space-y-1.5">
            {resumen.por_categoria.map((c) => (
              <li key={c.categoria} className="text-sm">
                <div className="flex justify-between"><span>{c.nombre}</span><span className="font-medium">{pesos(c.total)}{c.iva ? <span className="text-xs text-slate-500"> · IVA {pesos(c.iva)}</span> : null}</span></div>
                <div className="mt-0.5 h-1.5 rounded bg-slate-100"><div className="h-1.5 rounded bg-[#243f8c]" style={{ width: `${Math.max(2, Math.round((c.total / (resumen.total || 1)) * 100))}%` }} /></div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(300px,0.8fr)_1.4fr]">
        <form onSubmit={guardar} className="tarjeta space-y-3 p-4">
          <h2 className="text-lg font-bold text-slate-900">{editando ? "Editar gasto" : "Cargar gasto"}</h2>
          <div className="grid grid-cols-2 gap-3">
            <label className="text-sm font-medium text-slate-700">Fecha *<input type="date" value={form.fecha || primerDiaDe(mes)} onChange={campo("fecha")} className="campo mt-1 w-full text-sm" /></label>
            <label className="text-sm font-medium text-slate-700">Categoría *
              <select value={form.categoria} onChange={campo("categoria")} className="campo mt-1 w-full text-sm">
                <option value="">Elegí…</option>
                {activas.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
                {editando && form.categoria && !activas.some((c) => c.id === form.categoria) && <option value={form.categoria}>{nombreCategoria(form.categoria)}</option>}
              </select>
            </label>
          </div>
          <label className="block text-sm font-medium text-slate-700">Proveedor<input value={form.proveedor} onChange={campo("proveedor")} placeholder="Ej.: Movistar, YPF, Meta" className="campo mt-1 w-full text-sm" /></label>
          <label className="block text-sm font-medium text-slate-700">Descripción<input value={form.descripcion} onChange={campo("descripcion")} placeholder="Ej.: abono línea 2494…" className="campo mt-1 w-full text-sm" /></label>
          <div className="grid grid-cols-2 gap-3">
            <label className="text-sm font-medium text-slate-700">Importe total (con IVA) *<input inputMode="decimal" value={form.importe_total} onChange={campo("importe_total")} placeholder="0,00" className="campo mt-1 w-full text-sm" /></label>
            <label className="text-sm font-medium text-slate-700">IVA (opcional)
              <span className="mt-1 flex gap-1">
                <input inputMode="decimal" value={form.iva} onChange={campo("iva")} placeholder="Si tenés factura A" className="campo w-full text-sm" />
                <button type="button" title="IVA contenido al 21 %" className="btn btn-fantasma btn-sm" onClick={() => setForm({ ...form, iva: ivaContenido(form.importe_total) })}>21 %</button>
              </span>
            </label>
          </div>
          <label className="block text-sm font-medium text-slate-700">Medio de pago
            <select value={form.medio_pago} onChange={campo("medio_pago")} className="campo mt-1 w-full text-sm">
              <option value="">—</option>
              {medios.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
            </select>
          </label>
          <div className="text-sm">
            <span className="font-medium text-slate-700">Comprobante (foto o PDF)</span>
            {form.comprobante ? (
              <p className="mt-1 flex items-center gap-2"><a href={form.comprobante.url} target="_blank" rel="noopener noreferrer" className="text-[#243f8c] underline">{form.comprobante.tipo === "pdf" ? "Ver PDF" : "Ver foto"}</a><button type="button" className="text-xs text-red-700 hover:underline" onClick={() => setForm({ ...form, comprobante: null })}>Quitar</button></p>
            ) : (
              <input type="file" accept="image/*,application/pdf" capture="environment" disabled={ocupado === "subir"} onChange={(e) => subirComprobante(e.target.files?.[0])} className="mt-1 block w-full text-sm" />
            )}
            {ocupado === "subir" && <p className="text-xs text-slate-500">Subiendo…</p>}
          </div>
          {!editando?.origen_fijo_id && (
            <label className="flex items-start gap-2 rounded-lg border border-slate-200 p-3 text-sm">
              <input type="checkbox" checked={form.fijo_mensual} onChange={campo("fijo_mensual")} className="mt-0.5 h-4 w-4 accent-[#243f8c]" />
              <span><strong>Gasto fijo mensual</strong><span className="block text-xs text-slate-500">Se carga solo todos los meses con el mismo importe (podés corregir cada mes). Destildalo para que deje de repetirse.</span></span>
            </label>
          )}
          {editando?.origen_fijo_id && <p className="text-xs text-slate-500">Copia automática de un gasto fijo: lo que cambies acá vale sólo para este mes.</p>}
          <div className="flex gap-2">
            <button type="submit" disabled={ocupado === "guardar" || ocupado === "subir"} className="btn btn-primario btn-sm">{ocupado === "guardar" ? "Guardando…" : editando ? "Guardar cambios" : "Cargar gasto"}</button>
            {editando && <button type="button" onClick={limpiar} className="btn btn-fantasma btn-sm">Cancelar</button>}
          </div>
        </form>

        <section className="tarjeta overflow-x-auto p-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold text-slate-900">Gastos de {nombreMesLargo(mes)}</h2>
            <label className="flex items-center gap-1.5 text-xs text-slate-600"><input type="checkbox" checked={verBajas} onChange={(e) => { setVerBajas(e.target.checked); cargar(mes, e.target.checked); }} /> Ver dados de baja</label>
          </div>
          <table className="w-full min-w-[640px] text-sm">
            <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-1.5">Fecha</th><th>Categoría</th><th>Proveedor / detalle</th><th className="text-right">Total</th><th className="text-right">IVA</th><th>Pago</th><th></th></tr></thead>
            <tbody>
              {(datos?.gastos || []).map((g) => (
                <tr key={g._id} className={`border-b border-slate-100 ${g.activo === false ? "text-slate-400 line-through" : ""}`}>
                  <td className="py-1.5">{fechaCorta(g.fecha)}</td>
                  <td>{nombreCategoria(g.categoria)}{g.fijo_mensual && <span className="ml-1 rounded bg-sky-100 px-1 text-[10px] font-semibold text-sky-800">FIJO</span>}{g.origen_fijo_id && <span className="ml-1 rounded bg-slate-100 px-1 text-[10px] text-slate-600">mensual</span>}</td>
                  <td>{g.proveedor || "—"}{g.descripcion ? <span className="block text-xs text-slate-500">{g.descripcion}</span> : null}</td>
                  <td className="text-right font-medium">{pesos(g.importe_total)}</td>
                  <td className="text-right">{g.iva ? pesos(g.iva) : "—"}</td>
                  <td className="text-xs">{nombreMedio(g.medio_pago)}{g.comprobante?.url && <a href={g.comprobante.url} target="_blank" rel="noopener noreferrer" className="block text-[#243f8c] underline">{g.comprobante.tipo === "pdf" ? "PDF" : "Foto"}</a>}</td>
                  <td className="whitespace-nowrap text-right">
                    {g.activo === false ? (
                      <button type="button" className="text-xs font-semibold text-[#243f8c] hover:underline" onClick={() => reactivar(g)}>Reactivar</button>
                    ) : (
                      <>
                        <button type="button" className="text-xs font-semibold text-[#243f8c] hover:underline" onClick={() => { setEditando(g); setForm(formularioDesde(g)); window.scrollTo({ top: 0, behavior: "smooth" }); }}>Editar</button>
                        <button type="button" className="ml-2 text-xs font-semibold text-red-700 hover:underline" onClick={() => baja(g)}>Dar de baja</button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
              {!(datos?.gastos || []).length && <tr><td colSpan={7} className="py-3 text-slate-500">{datos ? "No hay gastos cargados este mes." : "Cargando…"}</td></tr>}
            </tbody>
          </table>
        </section>
      </div>

      <section className="tarjeta mt-4 p-4">
        <button type="button" onClick={() => setVerCategorias(!verCategorias)} className="font-semibold text-[#243f8c] hover:underline" aria-expanded={verCategorias}>
          {verCategorias ? "Ocultar categorías" : "Editar categorías"}
        </button>
        {verCategorias && <EditorCategorias categorias={categorias} alGuardar={(texto, error) => { setAviso({ tipo: error ? "error" : "ok", texto }); if (!error) cargar(); }} />}
      </section>
    </main>
  );
}

function EditorCategorias({ categorias, alGuardar }) {
  const [lista, setLista] = useState(() => categorias.map((c) => ({ ...c })));
  const [nueva, setNueva] = useState("");

  async function guardar() {
    const r = await pedidoAdmin("/gastos-empresa/categorias", { method: "PUT", body: JSON.stringify({ categorias: lista }) });
    if (r.ok) setLista(r.datos.categorias);
    alGuardar(r.ok ? "Categorías guardadas." : errorAdmin(r, "No se pudieron guardar las categorías."), !r.ok);
  }

  return (
    <div className="mt-3 space-y-2">
      <p className="text-xs text-slate-500">Podés renombrar, desactivar o sumar categorías. Una categoría con gastos no se borra: queda desactivada para conservar el historial.</p>
      {lista.map((c, i) => (
        <div key={c.id || `nueva-${i}`} className="flex items-center gap-2">
          <input value={c.nombre} onChange={(e) => setLista(lista.map((x, j) => (j === i ? { ...x, nombre: e.target.value } : x)))} className="campo w-72 text-sm" aria-label="Nombre de la categoría" />
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={c.activa !== false} onChange={(e) => setLista(lista.map((x, j) => (j === i ? { ...x, activa: e.target.checked } : x)))} /> Activa</label>
        </div>
      ))}
      <div className="flex items-center gap-2">
        <input value={nueva} onChange={(e) => setNueva(e.target.value)} placeholder="Nueva categoría" className="campo w-72 text-sm" />
        <button type="button" className="btn btn-fantasma btn-sm" onClick={() => { if (nueva.trim()) { setLista([...lista, { nombre: nueva.trim(), activa: true }]); setNueva(""); } }}>Agregar</button>
      </div>
      <button type="button" className="btn btn-secundario btn-sm" onClick={guardar}>Guardar categorías</button>
    </div>
  );
}
