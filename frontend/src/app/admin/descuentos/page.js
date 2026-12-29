"use client";
import { useCallback, useState } from "react";
import { pedidoAdmin } from "../../../lib/admin";
import { fechaCorta, porcentaje } from "../../../lib/etapa2.mjs";
import { valoresFaceta } from "../../../lib/paginacion.mjs";
import { BuscadorCliente } from "../../../components/BuscadoresAdmin";
import { AvisoAdmin, EncabezadoAdmin, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";
import ReglasMayorista from "../../../components/ReglasMayorista";

const TIPOS = [["cliente", "Cliente"], ["marca", "Marca"], ["categoria", "Rubro / línea"]];
const VACIO = { tipo: "marca", valor: "", porcentaje: "", acumulable: false, cliente_email: "", nombre: "", desde: "", hasta: "", nota: "" };

export default function DescuentosPage() {
  const [descuentos, setDescuentos] = useState([]);
  const [opciones, setOpciones] = useState({ marca: [], categoria: [], tipo: [] });
  const [form, setForm] = useState(VACIO);
  const [aviso, setAviso] = useState(null);

  const cargar = useCallback(async () => {
    // Marcas y rubros salen de un resumen del servidor (no se baja el catálogo).
    const [d, p] = await Promise.all([pedidoAdmin("/descuentos/"), pedidoAdmin("/productos/admin/opciones")]);
    if (d.ok) setDescuentos(d.datos);
    else setAviso({ tipo: "error", texto: errorAdmin(d, "No se pudieron cargar los descuentos.") });
    if (p.ok && p.datos) setOpciones({ marca: valoresFaceta(p.datos.marcas), categoria: valoresFaceta(p.datos.categorias), tipo: valoresFaceta(p.datos.tipos) });
  }, []);
  useCargaAdmin(cargar);

  const campo = (clave) => (e) => setForm({ ...form, [clave]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  async function crear(e) {
    e.preventDefault();
    const cuerpo = {
      ...form,
      porcentaje: Number(form.porcentaje),
      desde: form.desde || null,
      hasta: form.hasta || null,
      cliente_email: form.tipo === "cliente" ? "" : form.cliente_email,
    };
    const r = await pedidoAdmin("/descuentos/", { method: "POST", body: JSON.stringify(cuerpo) });
    setAviso(r.ok ? { tipo: "ok", texto: "Descuento creado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo crear.") });
    if (r.ok) {
      setForm(VACIO);
      cargar();
    }
  }

  async function cambiar(id, cambios, texto) {
    const r = await pedidoAdmin(`/descuentos/${id}`, { method: "PUT", body: JSON.stringify(cambios) });
    setAviso(r.ok ? { tipo: "ok", texto } : { tipo: "error", texto: errorAdmin(r, "No se pudo guardar.") });
    cargar();
  }

  async function eliminar(id) {
    if (!window.confirm("¿Eliminar este descuento?")) return;
    const r = await pedidoAdmin(`/descuentos/${id}`, { method: "DELETE" });
    setAviso(r.ok ? { tipo: "ok", texto: "Descuento eliminado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo eliminar.") });
    cargar();
  }

  const etiquetaTipo = Object.fromEntries(TIPOS);

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin
        titulo="Descuentos especiales"
        descripcion="Por cliente, por marca o por rubro. En el checkout se aplica el mejor descuento que corresponda a cada artículo (no se suman), salvo los marcados como acumulables, que se agregan encima. El cliente lo ve como descuento. Los productos de solo consulta no llevan descuento."
      />
      <AvisoAdmin aviso={aviso} />

      <div className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
        <form onSubmit={crear} className="tarjeta space-y-2 p-4" aria-label="Nuevo descuento">
          <h2 className="font-bold text-slate-900">Nuevo descuento</h2>
          <label className="block text-sm text-slate-700">Tipo
            <select value={form.tipo} onChange={(e) => setForm({ ...form, tipo: e.target.value, valor: "" })} className="campo mt-1 w-full">
              {TIPOS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="block text-sm text-slate-700">{form.tipo === "cliente" ? "Email del cliente" : form.tipo === "marca" ? "Marca" : "Rubro"}
            {form.tipo === "cliente" ? (
              <div className="mt-1"><BuscadorCliente valor={form.valor} alCambiar={(v) => setForm((f) => ({ ...f, valor: v }))} textoAlElegir={(c) => c.email} inputProps={{ required: true, type: "email", autoCapitalize: "none" }} /></div>
            ) : (
              <input list={`lista-${form.tipo}`} required value={form.valor} onChange={campo("valor")} className="campo mt-1 w-full" />
            )}
            {form.tipo !== "cliente" && <datalist id={`lista-${form.tipo}`}>{opciones[form.tipo].map((o) => <option key={o} value={o} />)}</datalist>}
          </label>
          {form.tipo !== "cliente" && (
            <label className="block text-sm text-slate-700">Solo para el cliente (opcional)
              <div className="mt-1"><BuscadorCliente valor={form.cliente_email} alCambiar={(v) => setForm((f) => ({ ...f, cliente_email: v }))} textoAlElegir={(c) => c.email} placeholder="vacío = todos los clientes" inputProps={{ type: "email", autoCapitalize: "none" }} /></div>
            </label>
          )}
          <label className="block text-sm text-slate-700">Porcentaje
            <input type="number" min="0.1" max="90" step="0.1" required value={form.porcentaje} onChange={campo("porcentaje")} className="campo mt-1 w-full" />
          </label>
          <label className="block text-sm text-slate-700">Nombre visible (opcional)<input value={form.nombre} onChange={campo("nombre")} placeholder="Ej.: Descuento EMTOP" className="campo mt-1 w-full" /></label>
          <div className="grid grid-cols-2 gap-2">
            <label className="block text-sm text-slate-700">Desde<input type="date" value={form.desde} onChange={campo("desde")} className="campo mt-1 w-full" /></label>
            <label className="block text-sm text-slate-700">Hasta<input type="date" value={form.hasta} onChange={campo("hasta")} className="campo mt-1 w-full" /></label>
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={form.acumulable} onChange={campo("acumulable")} /> Acumulable (se suma a otro descuento)</label>
          <button type="submit" className="btn btn-primario">Crear</button>
        </form>

        <section className="tarjeta overflow-x-auto p-4">
          <h2 className="font-bold text-slate-900">Descuentos cargados</h2>
          {descuentos.length ? (
            <table className="mt-3 w-full min-w-[640px] text-sm">
              <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Tipo</th><th>A quién / qué</th><th className="text-right">%</th><th>Vigencia</th><th>Estado</th><th></th></tr></thead>
              <tbody>
                {descuentos.map((d) => (
                  <tr key={d._id} className={`border-b border-slate-100 ${d.activo ? "" : "text-slate-400"}`}>
                    <td className="py-1.5">{etiquetaTipo[d.tipo] || d.tipo}{d.acumulable ? <span className="block text-[11px] text-blue-700">acumulable</span> : null}</td>
                    <td>{d.nombre ? <strong>{d.nombre} </strong> : null}{d.valor}{d.cliente_email ? <span className="block text-xs">solo {d.cliente_email}</span> : null}</td>
                    <td className="text-right font-semibold">{porcentaje(d.porcentaje)}</td>
                    <td className="text-xs">{d.desde ? fechaCorta(d.desde) : "siempre"} → {d.hasta ? fechaCorta(d.hasta) : "sin fin"}</td>
                    <td>{d.activo ? "Activo" : "Pausado"}</td>
                    <td className="space-x-1 whitespace-nowrap text-right">
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => cambiar(d._id, { activo: !d.activo }, d.activo ? "Descuento pausado." : "Descuento activado.")}>{d.activo ? "Pausar" : "Activar"}</button>
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => eliminar(d._id)}>Eliminar</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="mt-2 text-sm text-slate-500">No hay descuentos especiales.</p>}
        </section>
      </div>

      <ReglasMayorista opciones={opciones} />
    </main>
  );
}
