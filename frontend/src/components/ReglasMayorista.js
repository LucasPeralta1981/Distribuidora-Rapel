"use client";
import { useCallback, useEffect, useState } from "react";
import { pedidoAdmin } from "../lib/admin";
import { porcentaje } from "../lib/etapa2.mjs";
import {
  FORM_VACIO,
  alcanceRegla,
  cuerpoRegla,
  formDesdeRegla,
  ordenarReglas,
  resumenVistaPrevia,
  validarRegla,
} from "../lib/reglasMayorista.mjs";
import { AvisoAdmin, errorAdmin, useCargaAdmin } from "./PanelAdmin";

const pesos = (n) => `$${Number(n || 0).toLocaleString("es-AR", { maximumFractionDigits: 0 })}`;

// Precio mayorista (clientes B2B) por marca y, opcionalmente, por rubro dentro de la marca.
export default function ReglasMayorista({ opciones }) {
  const [reglas, setReglas] = useState([]);
  const [form, setForm] = useState(FORM_VACIO);
  const [editando, setEditando] = useState(null);
  const [vista, setVista] = useState(null);
  const [aviso, setAviso] = useState(null);

  const [cargadas, setCargadas] = useState(false);

  // Si la primera lectura falla (p. ej. la sesión todavía se estaba
  // renovando o el servidor recién arrancaba) reintenta una vez antes de avisar.
  const cargar = useCallback(async (reintento = true) => {
    let r = await pedidoAdmin("/reglas-mayorista/");
    if (!(r.ok && Array.isArray(r.datos)) && reintento) {
      await new Promise((listo) => window.setTimeout(listo, 1200));
      r = await pedidoAdmin("/reglas-mayorista/");
    }
    if (r.ok && Array.isArray(r.datos)) {
      setReglas(ordenarReglas(r.datos));
      setCargadas(true);
    } else {
      setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudieron cargar las reglas mayoristas.") });
    }
  }, []);
  useCargaAdmin(cargar);

  // Al volver a la pestaña, relee la lista (por si se cargó una regla en otra).
  useEffect(() => {
    const alVolver = () => { if (document.visibilityState === "visible") cargar(false); };
    document.addEventListener("visibilitychange", alVolver);
    return () => document.removeEventListener("visibilitychange", alVolver);
  }, [cargar]);

  // Vista previa: cuántos productos toca la regla (con una pausa al tipear).
  useEffect(() => {
    if (validarRegla(form)) return undefined;
    const id = setTimeout(async () => {
      const r = await pedidoAdmin("/reglas-mayorista/vista-previa", {
        method: "POST",
        body: JSON.stringify({ ...cuerpoRegla(form), regla_id: editando || "" }),
      });
      setVista(r.ok ? r.datos : null);
    }, 500);
    return () => clearTimeout(id);
  }, [form, editando]);

  const vistaVisible = validarRegla(form) ? null : vista;
  const campo = (clave) => (e) => setForm({ ...form, [clave]: e.target.value });

  function limpiar() {
    setForm(FORM_VACIO);
    setEditando(null);
    setVista(null);
  }

  async function guardar(e) {
    e.preventDefault();
    const error = validarRegla(form);
    if (error) {
      setAviso({ tipo: "error", texto: error });
      return;
    }
    const r = editando
      ? await pedidoAdmin(`/reglas-mayorista/${editando}`, { method: "PUT", body: JSON.stringify(cuerpoRegla(form)) })
      : await pedidoAdmin("/reglas-mayorista/", { method: "POST", body: JSON.stringify(cuerpoRegla(form)) });
    setAviso(r.ok ? { tipo: "ok", texto: editando ? "Regla guardada." : "Regla creada." } : { tipo: "error", texto: errorAdmin(r, "No se pudo guardar la regla.") });
    if (r.ok) {
      limpiar();
      cargar();
    }
  }

  async function pausar(regla) {
    const r = await pedidoAdmin(`/reglas-mayorista/${regla._id}`, { method: "PUT", body: JSON.stringify({ activo: !regla.activo }) });
    setAviso(r.ok ? { tipo: "ok", texto: regla.activo ? "Regla pausada." : "Regla activada." } : { tipo: "error", texto: errorAdmin(r, "No se pudo guardar.") });
    cargar();
  }

  async function eliminar(regla) {
    if (!window.confirm(`¿Eliminar la regla ${alcanceRegla(regla)}?`)) return;
    const r = await pedidoAdmin(`/reglas-mayorista/${regla._id}`, { method: "DELETE" });
    setAviso(r.ok ? { tipo: "ok", texto: "Regla eliminada." } : { tipo: "error", texto: errorAdmin(r, "No se pudo eliminar.") });
    if (editando === regla._id) limpiar();
    cargar();
  }

  async function quitarManuales(regla) {
    const url = `/reglas-mayorista/${regla._id}/quitar-precios-manuales`;
    const previa = await pedidoAdmin(url, { method: "POST", body: JSON.stringify({ aplicar: false }) });
    if (!previa.ok) {
      setAviso({ tipo: "error", texto: errorAdmin(previa, "No se pudo revisar.") });
      return;
    }
    const n = previa.datos.productos;
    if (!n) {
      setAviso({ tipo: "ok", texto: "Ningún producto de esta regla tiene precio mayorista manual." });
      return;
    }
    if (!window.confirm(`${n} producto${n === 1 ? "" : "s"} de esta regla tienen precio mayorista cargado a mano, que gana sobre la regla. ¿Borrarlo para que usen la regla?`)) return;
    const r = await pedidoAdmin(url, { method: "POST", body: JSON.stringify({ aplicar: true }) });
    setAviso(r.ok ? { tipo: "ok", texto: `Listo: ${n} producto${n === 1 ? "" : "s"} pasan a usar la regla.` } : { tipo: "error", texto: errorAdmin(r, "No se pudo aplicar.") });
  }

  return (
    <section className="mt-8" aria-label="Precio mayorista por marca y rubro">
      <h2 className="text-lg font-bold text-slate-900">Precio mayorista (clientes B2B)</h2>
      <p className="mt-1 max-w-3xl text-sm text-slate-600">
        Descuento sobre el precio público para las cuentas mayoristas, por marca y, si querés, por rubro dentro de la marca
        (ej.: EMTOP 25 %, EMTOP con «batería» en el nombre 15 %). Orden: precio mayorista cargado a mano en el producto →
        regla más específica (marca + rubro) → regla de la marca. Nunca queda debajo del costo. Se calcula en el momento, así
        que sigue valiendo cuando se actualiza la lista del proveedor.
      </p>
      <AvisoAdmin aviso={aviso} />

      <div className="mt-4 grid gap-6 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
        <form onSubmit={guardar} className="tarjeta space-y-2 p-4" aria-label={editando ? "Editar regla mayorista" : "Nueva regla mayorista"}>
          <h3 className="font-bold text-slate-900">{editando ? "Editar regla" : "Nueva regla"}</h3>
          <label className="block text-sm text-slate-700">Marca
            <input list="reglas-marcas" required value={form.marca} onChange={campo("marca")} className="campo mt-1 w-full" />
            <datalist id="reglas-marcas">{(opciones?.marca || []).map((o) => <option key={o} value={o} />)}</datalist>
          </label>
          <label className="block text-sm text-slate-700">Rubro (opcional)
            <input list="reglas-rubros" value={form.categoria} onChange={campo("categoria")} placeholder="vacío = todos" className="campo mt-1 w-full" />
            <datalist id="reglas-rubros">{(opciones?.categoria || []).map((o) => <option key={o} value={o} />)}</datalist>
          </label>
          <label className="block text-sm text-slate-700">Subrubro (opcional)
            <input list="reglas-tipos" value={form.subcategoria} onChange={campo("subcategoria")} placeholder="vacío = todos" className="campo mt-1 w-full" />
            <datalist id="reglas-tipos">{(opciones?.tipo || []).map((o) => <option key={o} value={o} />)}</datalist>
          </label>
          <label className="block text-sm text-slate-700">Nombre contiene (opcional)
            <input value={form.contiene} onChange={campo("contiene")} placeholder="Ej.: batería, inalámbrico" className="campo mt-1 w-full" />
            <span className="mt-0.5 block text-xs text-slate-500">Separá con comas; alcanza con una. Sin acentos ni mayúsculas.</span>
          </label>
          <label className="block text-sm text-slate-700">Descuento sobre precio público (%)
            <input type="number" min="0.1" max="90" step="0.1" required value={form.porcentaje} onChange={campo("porcentaje")} className="campo mt-1 w-full" />
          </label>
          <label className="block text-sm text-slate-700">Nombre interno (opcional)<input value={form.nombre} onChange={campo("nombre")} placeholder="Ej.: Herramientas a batería" className="campo mt-1 w-full" /></label>

          {vistaVisible ? (
            <div className="rounded-md bg-slate-50 p-2 text-xs text-slate-700" aria-live="polite">
              <p className="font-semibold">{resumenVistaPrevia(vistaVisible)}</p>
              {vistaVisible.ejemplos?.length ? (
                <ul className="mt-1 space-y-0.5">
                  {vistaVisible.ejemplos.slice(0, 5).map((e) => (
                    <li key={e.codigo}>{e.codigo} · {pesos(e.precio)} → <strong>{pesos(e.precio_mayorista)}</strong>{e.topeado_por_costo ? " (costo)" : ""}</li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}

          <div className="flex gap-2">
            <button type="submit" className="btn btn-primario">{editando ? "Guardar" : "Crear"}</button>
            {editando ? <button type="button" className="btn btn-fantasma" onClick={limpiar}>Cancelar</button> : null}
          </div>
        </form>

        <div className="tarjeta overflow-x-auto p-4">
          <h3 className="font-bold text-slate-900">Reglas cargadas</h3>
          {reglas.length ? (
            <table className="mt-3 w-full min-w-[600px] text-sm">
              <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Alcance</th><th className="text-right">Descuento</th><th>Estado</th><th></th></tr></thead>
              <tbody>
                {reglas.map((r) => (
                  <tr key={r._id} className={`border-b border-slate-100 ${r.activo ? "" : "text-slate-400"}`}>
                    <td className="py-1.5">{r.nombre ? <strong className="block">{r.nombre}</strong> : null}{alcanceRegla(r)}</td>
                    <td className="text-right font-semibold">{porcentaje(r.porcentaje)}</td>
                    <td>{r.activo ? "Activa" : "Pausada"}</td>
                    <td className="space-x-1 whitespace-nowrap text-right">
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => { setEditando(r._id); setForm(formDesdeRegla(r)); }}>Editar</button>
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => pausar(r)}>{r.activo ? "Pausar" : "Activar"}</button>
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => quitarManuales(r)} title="Borra el precio mayorista cargado a mano en los productos de esta regla">Usar regla</button>
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => eliminar(r)}>Eliminar</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : !cargadas ? <p className="mt-2 text-sm text-slate-500">Cargando reglas…</p> : <p className="mt-2 text-sm text-slate-500">Todavía no hay reglas: los mayoristas pagan el precio mayorista cargado en cada producto, o el público si no tiene.</p>}
        </div>
      </div>
    </section>
  );
}
