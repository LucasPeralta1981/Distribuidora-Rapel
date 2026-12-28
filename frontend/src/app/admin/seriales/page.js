"use client";
import { Suspense, useCallback, useState } from "react";
import { useSearchParams } from "next/navigation";
import { pedidoAdmin } from "../../../lib/admin";
import { ESTADOS_SERIAL, fechaCorta, fechaHora } from "../../../lib/etapa2.mjs";
import { AvisoAdmin, EncabezadoAdmin, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";

const ETIQUETA = Object.fromEntries(ESTADOS_SERIAL);

export default function SerialesPage() {
  return (
    <Suspense fallback={<main className="mx-auto max-w-7xl px-4 py-6 text-sm text-slate-500">Cargando…</main>}>
      <Seriales />
    </Suspense>
  );
}

function Seriales() {
  const parametros = useSearchParams();
  const pedidoInicial = parametros.get("pedido") || "";
  const [pedidoId, setPedidoId] = useState(pedidoInicial);
  const [pedido, setPedido] = useState(null);
  const [delPedido, setDelPedido] = useState([]);
  const [texto, setTexto] = useState({});
  const [garantia, setGarantia] = useState("12");
  const [busqueda, setBusqueda] = useState("");
  const [encontrados, setEncontrados] = useState(null);
  const [cambio, setCambio] = useState({});
  const [aviso, setAviso] = useState(null);

  const cargarPedido = useCallback(async (id = pedidoInicial) => {
    if (!id) return;
    const [p, s] = await Promise.all([
      pedidoAdmin(`/pedidos/${encodeURIComponent(id)}`),
      pedidoAdmin(`/seriales/pedido/${encodeURIComponent(id)}`),
    ]);
    if (!p.ok) {
      setPedido(null);
      setAviso({ tipo: "error", texto: errorAdmin(p, "No se encontró el pedido.") });
      return;
    }
    setPedido(p.datos);
    setDelPedido(s.ok && Array.isArray(s.datos) ? s.datos : []);
  }, [pedidoInicial]);
  useCargaAdmin(cargarPedido);

  async function registrar(codigo) {
    const seriales = String(texto[codigo] || "").split(/[\n,;]+/).map((s) => s.trim()).filter(Boolean);
    if (!seriales.length) return setAviso({ tipo: "error", texto: "Escribí al menos un número de serie." });
    const r = await pedidoAdmin("/seriales/", {
      method: "POST",
      body: JSON.stringify({ pedido_id: pedido._id, producto_codigo: codigo, seriales, garantia_meses: garantia === "" ? null : Number(garantia) }),
    });
    setAviso(r.ok ? { tipo: "ok", texto: `${r.datos.registrados} número(s) de serie registrados.` } : { tipo: "error", texto: errorAdmin(r, "No se pudieron registrar.") });
    if (r.ok) {
      setTexto({ ...texto, [codigo]: "" });
      cargarPedido(pedido._id);
    }
  }

  async function buscar(e) {
    e?.preventDefault();
    if (busqueda.trim().length < 2) return;
    const r = await pedidoAdmin(`/seriales/buscar?q=${encodeURIComponent(busqueda.trim())}`);
    if (r.ok) setEncontrados(r.datos);
    else setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo buscar.") });
  }

  async function cambiarEstado(serial) {
    const datos = cambio[serial._id] || {};
    const r = await pedidoAdmin(`/seriales/${serial._id}/estado`, {
      method: "PATCH",
      body: JSON.stringify({ estado: datos.estado || serial.estado, nota: datos.nota || "", serial_reemplazo: datos.reemplazo || null }),
    });
    setAviso(r.ok ? { tipo: "ok", texto: "Estado actualizado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo actualizar.") });
    if (r.ok) {
      setCambio({ ...cambio, [serial._id]: {} });
      buscar();
      if (pedido) cargarPedido(pedido._id);
    }
  }

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin titulo="Números de serie y garantías" descripcion="Registrá el número de serie de cada unidad vendida y buscalo después para garantías o fallas." />
      <AvisoAdmin aviso={aviso} />

      <div className="mt-5 grid gap-6 lg:grid-cols-2">
        <section className="tarjeta p-4">
          <h2 className="font-bold text-slate-900">Registrar en un pedido</h2>
          <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); cargarPedido(pedidoId.trim()); }}>
            <input value={pedidoId} onChange={(e) => setPedidoId(e.target.value)} placeholder="ID del pedido" className="campo flex-1 text-sm" />
            <button type="submit" className="btn btn-secundario btn-sm">Abrir</button>
          </form>
          {pedido && (
            <div className="mt-3 text-sm">
              <p className="text-slate-600">{pedido.cliente_email} · {fechaCorta(pedido.fecha)} · {pedido.estado}</p>
              <label className="mt-2 block text-xs text-slate-600">Garantía (meses)
                <input type="number" min="0" max="120" value={garantia} onChange={(e) => setGarantia(e.target.value)} className="campo ml-2 w-20 text-sm" />
              </label>
              {(pedido.items || []).map((item) => {
                const cargados = delPedido.filter((s) => s.producto_codigo === item.codigo);
                return (
                  <div key={item.codigo} className="mt-3 rounded-lg border border-slate-200 p-2">
                    <p className="font-medium">{item.nombre} <span className="font-mono text-xs text-slate-500">{item.codigo}</span> · {cargados.length}/{item.cantidad} con serie</p>
                    {cargados.length > 0 && <p className="text-xs text-slate-500">{cargados.map((s) => s.serial).join(", ")}</p>}
                    {cargados.length < item.cantidad && (
                      <div className="mt-1 flex gap-2">
                        <textarea rows={2} value={texto[item.codigo] || ""} onChange={(e) => setTexto({ ...texto, [item.codigo]: e.target.value })} placeholder="Un número por línea" className="campo flex-1 text-sm" />
                        <button type="button" className="btn btn-primario btn-sm self-start" onClick={() => registrar(item.codigo)}>Guardar</button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="tarjeta p-4">
          <h2 className="font-bold text-slate-900">Buscar por número de serie</h2>
          <form className="mt-2 flex gap-2" onSubmit={buscar}>
            <input value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder="Serie, email del cliente, pedido o código" className="campo flex-1 text-sm" />
            <button type="submit" className="btn btn-primario btn-sm">Buscar</button>
          </form>
          {encontrados && !encontrados.length && <p className="mt-3 text-sm text-slate-500">Sin resultados.</p>}
          <ul className="mt-3 space-y-3 text-sm">
            {(encontrados || []).map((s) => (
              <li key={s._id} className="rounded-lg border border-slate-200 p-3">
                <p className="font-mono font-semibold">{s.serial} <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 font-sans text-[11px]">{ETIQUETA[s.estado] || s.estado}</span></p>
                <p className="text-slate-600">{s.producto_nombre} ({s.producto_codigo}) · {s.cliente_email} · vendido {fechaCorta(s.fecha_venta)}{s.garantia_meses ? ` · garantía ${s.garantia_meses} meses` : ""}</p>
                <p className="text-xs text-slate-500">Pedido {s.pedido_id}{s.serial_reemplazo ? ` · reemplazado por ${s.serial_reemplazo}` : ""}</p>
                {s.historial?.length > 0 && (
                  <ul className="mt-1 text-xs text-slate-500">
                    {s.historial.map((h, i) => <li key={i}>{fechaHora(h.fecha)} — {ETIQUETA[h.estado] || h.estado}{h.nota ? `: ${h.nota}` : ""}</li>)}
                  </ul>
                )}
                <div className="mt-2 flex flex-wrap gap-2">
                  <select value={cambio[s._id]?.estado || s.estado} onChange={(e) => setCambio({ ...cambio, [s._id]: { ...cambio[s._id], estado: e.target.value } })} className="campo text-sm">
                    {ESTADOS_SERIAL.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                  <input value={cambio[s._id]?.nota || ""} onChange={(e) => setCambio({ ...cambio, [s._id]: { ...cambio[s._id], nota: e.target.value } })} placeholder="Nota (falla, diagnóstico…)" className="campo flex-1 text-sm" />
                  {(cambio[s._id]?.estado || s.estado) === "REEMPLAZADO" && (
                    <input value={cambio[s._id]?.reemplazo || ""} onChange={(e) => setCambio({ ...cambio, [s._id]: { ...cambio[s._id], reemplazo: e.target.value } })} placeholder="Serie nueva" className="campo w-36 text-sm" />
                  )}
                  <button type="button" className="btn btn-secundario btn-sm" onClick={() => cambiarEstado(s)}>Guardar estado</button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
