"use client";
import Link from "next/link";
import { useCallback, useState } from "react";
import { pedidoAdmin } from "../../../lib/admin";
import { fechaHora, pesos, porcentaje } from "../../../lib/etapa2.mjs";
import { AvisoAdmin, EncabezadoAdmin, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";
import LogisticaProveedores from "../../../components/LogisticaProveedores";

const VACIO = { empresa: "", contacto: "", email: "", telefono: "", cuit: "", sitio_web: "", conector: "", notas: "" };
const ESTADOS_CORRIDA = {
  EN_CURSO: "En curso…",
  OK: "OK",
  OK_CON_ERRORES: "OK con errores",
  FRENADA_ANTIBOT: "Frenada: anti-bot",
  FRENADA_LIMITE: "Frenada: límite de pedidos",
  ERROR: "Error",
  ABANDONADA: "Abandonada",
};

export default function ProveedoresPage() {
  const [proveedores, setProveedores] = useState([]);
  const [sync, setSync] = useState(null);
  const [diferencias, setDiferencias] = useState([]);
  const [form, setForm] = useState(VACIO);
  const [editando, setEditando] = useState(null);
  const [aviso, setAviso] = useState(null);
  const [ocupado, setOcupado] = useState(false);

  const cargar = useCallback(async () => {
    const [p, s, d] = await Promise.all([
      pedidoAdmin("/proveedores/"),
      pedidoAdmin("/sincronizacion/estado"),
      pedidoAdmin("/sincronizacion/diferencias"),
    ]);
    if (p.ok) setProveedores(p.datos);
    else setAviso({ tipo: "error", texto: errorAdmin(p, "No se pudieron cargar los proveedores.") });
    setSync(s.ok ? s.datos : null);
    setDiferencias(d.ok && Array.isArray(d.datos) ? d.datos : []);
  }, []);
  useCargaAdmin(cargar);

  const campo = (clave) => (e) => setForm({ ...form, [clave]: e.target.value });

  async function guardar(e) {
    e.preventDefault();
    setOcupado(true);
    const ruta = editando ? `/proveedores/${editando}` : "/proveedores/";
    const r = await pedidoAdmin(ruta, {
      method: editando ? "PATCH" : "POST",
      body: JSON.stringify(Object.fromEntries(Object.keys(VACIO).map((k) => [k, form[k] ?? ""]))),
    });
    setOcupado(false);
    if (!r.ok) return setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo guardar.") });
    setAviso({ tipo: "ok", texto: editando ? "Proveedor actualizado." : "Proveedor creado." });
    setForm(VACIO);
    setEditando(null);
    cargar();
  }

  async function desactivar(id) {
    if (!window.confirm("¿Desactivar este proveedor? Sus ofertas quedan guardadas.")) return;
    const r = await pedidoAdmin(`/proveedores/${id}`, { method: "DELETE" });
    setAviso(r.ok ? { tipo: "ok", texto: "Proveedor desactivado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo desactivar.") });
    cargar();
  }

  async function sincronizar(nombre) {
    setOcupado(true);
    const r = await pedidoAdmin(`/sincronizacion/ejecutar?conector=${encodeURIComponent(nombre)}`, { method: "POST" });
    setOcupado(false);
    setAviso(r.ok
      ? { tipo: "ok", texto: "Sincronización iniciada. Puede tardar unos minutos (va despacio a propósito para no saturar al proveedor). Tocá Actualizar para ver el resultado." }
      : { tipo: "error", texto: errorAdmin(r, "No se pudo iniciar la sincronización.") });
    cargar();
  }

  async function guardarConfig(cambios) {
    const r = await pedidoAdmin("/sincronizacion/configuracion", { method: "PUT", body: JSON.stringify(cambios) });
    setAviso(r.ok ? { tipo: "ok", texto: "Configuración guardada." } : { tipo: "error", texto: errorAdmin(r, "No se pudo guardar.") });
    cargar();
  }

  async function revisada(id) {
    const r = await pedidoAdmin(`/sincronizacion/ofertas/${id}/revisada`, { method: "POST" });
    if (!r.ok) setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo marcar.") });
    cargar();
  }

  const config = sync?.configuracion;

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin
        titulo="Proveedores y sincronización"
        descripcion="Proveedores, plazos de entrega y flete por bulto, su conector automático y el registro de cada sincronización de stock y precio. Las ofertas de cada producto se cargan en el Comparador."
      >
        <button type="button" className="btn btn-fantasma btn-sm" onClick={cargar}>Actualizar</button>
      </EncabezadoAdmin>
      <AvisoAdmin aviso={aviso} />

      <div className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
        <form onSubmit={guardar} className="tarjeta space-y-3 p-4" aria-label="Proveedor">
          <h2 className="font-bold text-slate-900">{editando ? "Editar proveedor" : "Nuevo proveedor"}</h2>
          {[["empresa", "Empresa *"], ["contacto", "Contacto"], ["email", "Email"], ["telefono", "Teléfono"], ["cuit", "CUIT"], ["sitio_web", "Sitio web"]].map(([clave, texto]) => (
            <label key={clave} className="block text-sm font-medium text-slate-700">{texto}
              <input value={form[clave] || ""} onChange={campo(clave)} required={clave === "empresa"} minLength={clave === "empresa" ? 2 : undefined} className="campo mt-1 w-full" />
            </label>
          ))}
          <label className="block text-sm font-medium text-slate-700">Conector automático
            <select value={form.conector || ""} onChange={campo("conector")} className="campo mt-1 w-full">
              <option value="">Ninguno (carga manual)</option>
              {(sync?.conectores || [{ nombre: "impotools" }]).map((c) => <option key={c.nombre} value={c.nombre}>{c.nombre}</option>)}
            </select>
          </label>
          <label className="block text-sm font-medium text-slate-700">Notas
            <textarea value={form.notas || ""} onChange={campo("notas")} rows={2} className="campo mt-1 w-full" />
          </label>
          <div className="flex gap-2">
            <button type="submit" disabled={ocupado} className="btn btn-primario">{editando ? "Guardar" : "Crear"}</button>
            {editando && <button type="button" className="btn btn-fantasma" onClick={() => { setEditando(null); setForm(VACIO); }}>Cancelar</button>}
          </div>
        </form>

        <section className="tarjeta overflow-x-auto p-4">
          <h2 className="font-bold text-slate-900">Proveedores</h2>
          {proveedores.length ? (
            <table className="mt-3 w-full min-w-[560px] text-sm">
              <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Empresa</th><th>Contacto</th><th>Conector</th><th>Estado</th><th></th></tr></thead>
              <tbody>
                {proveedores.map((p) => (
                  <tr key={p._id} className="border-b border-slate-100">
                    <td className="py-2 font-medium">{p.empresa}</td>
                    <td className="text-slate-600">{[p.contacto, p.telefono, p.email].filter(Boolean).join(" · ") || "—"}</td>
                    <td>{p.conector || "—"}</td>
                    <td>{p.activo === false ? <span className="text-slate-400">Inactivo</span> : "Activo"}</td>
                    <td className="space-x-1 text-right">
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => { setEditando(p._id); setForm({ ...VACIO, ...p }); }}>Editar</button>
                      {p.activo !== false && <button type="button" className="btn btn-fantasma btn-sm" onClick={() => desactivar(p._id)}>Desactivar</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="mt-2 text-sm text-slate-500">Todavía no hay proveedores.</p>}
        </section>
      </div>

      <LogisticaProveedores />

      <section className="tarjeta mt-6 p-4" aria-label="Sincronización">
        <h2 className="font-bold text-slate-900">Sincronización con proveedores</h2>
        {!sync && <p className="mt-2 text-sm text-slate-500">El servidor publicado todavía no tiene la sincronización (falta redesplegar el backend).</p>}
        {sync && (
          <>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {sync.conectores.map((c) => (
                <div key={c.nombre} className="rounded-lg border border-slate-200 p-3 text-sm">
                  <p className="font-semibold capitalize">{c.nombre} <span className={`ml-2 rounded px-1.5 py-0.5 text-[11px] ${c.habilitado ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-600"}`}>{c.habilitado ? "Activo" : "Apagado"}</span></p>
                  <p className="mt-1 text-slate-600">{c.descripcion}</p>
                  {!c.habilitado && <p className="mt-1 text-amber-800">{c.motivo}</p>}
                  <p className="mt-1 text-xs text-slate-500">Proveedores vinculados: {c.proveedores_vinculados}</p>
                  <button type="button" disabled={!c.habilitado || ocupado} onClick={() => sincronizar(c.nombre)} className="btn btn-primario btn-sm mt-2">Sincronizar ahora</button>
                </div>
              ))}
              <div className="rounded-lg border border-slate-200 p-3 text-sm">
                <label className="flex items-start gap-2">
                  <input type="checkbox" checked={Boolean(config?.actualizar_precios_automaticamente)}
                    onChange={(e) => {
                      if (e.target.checked && !window.confirm("Con esto activado, la sincronización cambia el precio público (base × coeficiente) cuando el proveedor cambia su precio. ¿Activar?")) return;
                      guardarConfig({ actualizar_precios_automaticamente: e.target.checked });
                    }} className="mt-1" />
                  <span><strong>Actualizar precios automáticamente</strong><br /><span className="text-slate-500">Apagado (recomendado): solo se marcan las diferencias para que las revises.</span></span>
                </label>
                <label className="mt-3 block">Diferencia mínima a marcar
                  <span className="ml-2 inline-flex items-center gap-1">
                    <input type="number" min="0" max="100" step="0.5" defaultValue={config?.umbral_diferencia_pct ?? 1} key={config?.umbral_diferencia_pct}
                      onBlur={(e) => Number(e.target.value) !== config?.umbral_diferencia_pct && guardarConfig({ umbral_diferencia_pct: Number(e.target.value) })}
                      className="campo w-20 text-sm" /> %
                  </span>
                </label>
              </div>
            </div>

            <h3 className="mt-5 text-sm font-semibold text-slate-800">Diferencias de precio pendientes ({sync.diferencias_pendientes})</h3>
            {diferencias.length ? (
              <div className="overflow-x-auto">
                <table className="mt-2 w-full min-w-[640px] text-sm">
                  <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Producto</th><th>SKU proveedor</th><th className="text-right">Base actual</th><th className="text-right">Base sugerida</th><th className="text-right">Diferencia</th><th></th></tr></thead>
                  <tbody>
                    {diferencias.map((o) => (
                      <tr key={o._id} className="border-b border-slate-100">
                        <td className="py-1.5"><Link className="text-[#243f8c] underline" href={`/admin/comparador?codigo=${encodeURIComponent(o.producto_codigo)}`}>{o.producto_codigo}</Link></td>
                        <td>{o.sku_proveedor}</td>
                        <td className="text-right">{pesos(o.sync?.precio_base_actual)}</td>
                        <td className="text-right">{pesos(o.sync?.precio_base_sugerido)}</td>
                        <td className={`text-right font-semibold ${o.sync?.diferencia_pct > 0 ? "text-red-700" : "text-emerald-700"}`}>{porcentaje(o.sync?.diferencia_pct)}</td>
                        <td className="text-right"><button type="button" className="btn btn-fantasma btn-sm" onClick={() => revisada(o._id)}>Revisada</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="mt-1 text-sm text-slate-500">No hay diferencias pendientes.</p>}

            <h3 className="mt-5 text-sm font-semibold text-slate-800">Últimas corridas</h3>
            {sync.corridas.length ? (
              <ul className="mt-2 divide-y divide-slate-100 text-sm">
                {sync.corridas.map((c) => (
                  <li key={c._id} className="py-2">
                    <span className="font-medium">{fechaHora(c.inicio)}</span> · {c.conector} · <strong>{ESTADOS_CORRIDA[c.estado] || c.estado}</strong>
                    {" "}· revisadas {c.revisadas} · actualizadas {c.actualizadas} · diferencias {c.diferencias} · precios cambiados {c.precios_actualizados} · no encontradas {c.no_encontradas}
                    {c.usuario ? <span className="text-slate-500"> · {c.usuario}</span> : null}
                    {c.errores?.length ? <p className="mt-0.5 text-xs text-red-700">{c.errores.slice(0, 3).join(" · ")}</p> : null}
                  </li>
                ))}
              </ul>
            ) : <p className="mt-1 text-sm text-slate-500">Todavía no se corrió ninguna sincronización.</p>}
          </>
        )}
      </section>
    </main>
  );
}
