"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { pedidoAdmin } from "../../../lib/admin";
import { ESTADOS_CLIENTE, estadoSinAcceso, fechaCorta } from "../../../lib/etapa2.mjs";
import { normalizarTexto } from "../../../lib/catalogo.mjs";
import { AvisoAdmin, EncabezadoAdmin, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";
import { solicitudesPendientes, tipoCliente, whatsappCliente } from "../../../lib/bandejaHoy.mjs";
import { rutaCuentaCliente } from "../../../lib/cuentaCorriente.mjs";

const ETIQUETA = Object.fromEntries(ESTADOS_CLIENTE.map(([k, v]) => [k, v.replace(/ \(.*\)$/, "")]));

export default function ClientesPage() {
  const [clientes, setClientes] = useState([]);
  const [cargado, setCargado] = useState(false);
  const [filtro, setFiltro] = useState({ texto: "", estado: "" });
  const [aviso, setAviso] = useState(null);

  const cargar = useCallback(async () => {
    const r = await pedidoAdmin("/clientes/gestion/lista");
    if (r.ok) setClientes(r.datos.clientes || []);
    else setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudieron cargar los clientes.") });
    setCargado(true);
  }, []);
  useCargaAdmin(cargar);

  const visibles = useMemo(() => {
    const q = normalizarTexto(filtro.texto);
    return clientes.filter((c) =>
      (!filtro.estado || c.estado_cliente === filtro.estado)
      && (!q || normalizarTexto(`${c.nombre} ${c.email} ${c.empresa} ${c.provincia}`).includes(q)));
  }, [clientes, filtro]);

  async function cambiarEstado(cliente, estado) {
    let nota = "";
    if (estadoSinAcceso(estado)) {
      const respuesta = window.prompt(`${cliente.email} no va a poder ingresar ni comprar. Su historial se conserva. Motivo (opcional):`, "");
      if (respuesta === null) return;
      nota = respuesta;
    } else if (estado === "MAYORISTA" && cliente.tipo !== "B2B") {
      if (!window.confirm(`¿Aprobar a ${cliente.email} como mayorista? Va a ver y comprar con los precios mayoristas.`)) return;
    }
    const r = await pedidoAdmin(`/clientes/${encodeURIComponent(cliente.email)}/estado`, { method: "PATCH", body: JSON.stringify({ estado, nota }) });
    setAviso(r.ok ? { tipo: "ok", texto: `Estado de ${cliente.email}: ${ETIQUETA[estado]}.` } : { tipo: "error", texto: errorAdmin(r, "No se pudo cambiar el estado.") });
    cargar();
  }

  // Taller/Comercio (B2B, precios mayoristas) <-> Particular (B2C).
  // También es el "Aprobar" de las solicitudes del registro.
  async function cambiarTipo(cliente, tipo) {
    let empresa = "";
    if (tipo === "B2B") {
      const sugerida = cliente.empresa || cliente.solicitud_mayorista?.empresa || "";
      const respuesta = window.prompt(
        `${cliente.nombre || cliente.email} va a ver y comprar con precios mayoristas.\nNombre del taller o comercio (opcional):`,
        sugerida
      );
      if (respuesta === null) return;
      empresa = respuesta.trim();
    } else if (!window.confirm(`¿Pasar a ${cliente.nombre || cliente.email} a Particular? Deja de ver los precios mayoristas.`)) {
      return;
    }
    const r = await pedidoAdmin(`/clientes/${encodeURIComponent(cliente.email)}/tipo`, { method: "POST", body: JSON.stringify({ tipo, empresa }) });
    setAviso(r.ok
      ? { tipo: "ok", texto: tipo === "B2B" ? `${cliente.email} ahora es Taller/Comercio: ya ve los precios mayoristas.` : `${cliente.email} ahora es Particular.` }
      : { tipo: "error", texto: errorAdmin(r, "No se pudo cambiar el tipo de cuenta.") });
    cargar();
  }

  async function rechazar(cliente) {
    const nota = window.prompt(`¿Rechazar el pedido de precios mayoristas de ${cliente.email}? Sigue como Particular. Motivo (opcional):`, "");
    if (nota === null) return;
    const r = await pedidoAdmin(`/clientes/${encodeURIComponent(cliente.email)}/solicitud-mayorista/rechazar`, { method: "POST", body: JSON.stringify({ nota }) });
    setAviso(r.ok ? { tipo: "ok", texto: "Solicitud rechazada." } : { tipo: "error", texto: errorAdmin(r, "No se pudo rechazar.") });
    cargar();
  }

  const porAprobar = useMemo(() => solicitudesPendientes(clientes), [clientes]);
  // Desde la bandeja Hoy (/admin/clientes#por-aprobar): baja a la lista cuando carga.
  useEffect(() => {
    if (porAprobar.length && window.location.hash === "#por-aprobar") {
      document.getElementById("por-aprobar")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [porAprobar.length]);

  async function borrar(cliente) {
    const confirmacion = window.prompt(`Borrado DEFINITIVO de ${cliente.email} (no tiene pedidos). Escribí su email para confirmar:`, "");
    if (confirmacion === null) return;
    const r = await pedidoAdmin(`/clientes/${encodeURIComponent(cliente.email)}?confirmar=${encodeURIComponent(confirmacion)}`, { method: "DELETE" });
    setAviso(r.ok ? { tipo: "ok", texto: "Cliente borrado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo borrar.") });
    cargar();
  }

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin titulo="Clientes" descripcion="Estados de cada cliente. Inactivo o bloqueado: no puede ingresar ni comprar, y se conserva todo su historial. Solo se puede borrar un cliente sin pedidos. Las cuentas nuevas se abren desde Pedidos → pestaña Clientes → Abrir cuenta de cliente. Para darle precios mayoristas a una cuenta, tocá «Pasar a Taller/Comercio»." />
      <AvisoAdmin aviso={aviso} />
      {porAprobar.length > 0 && (
        <section id="por-aprobar" aria-labelledby="titulo-por-aprobar" className="mt-4 rounded-xl border border-sky-300 bg-sky-50 p-4">
          <h2 id="titulo-por-aprobar" className="font-bold text-sky-900">Mayoristas por aprobar ({porAprobar.length})</h2>
          <p className="text-sm text-sky-800">Se registraron diciendo que tienen taller o comercio. Al aprobar, ven y compran con precios mayoristas.</p>
          <ul className="mt-3 divide-y divide-sky-200 rounded-lg border border-sky-200 bg-white">
            {porAprobar.map((c) => {
              const s = c.solicitud_mayorista || {};
              const whatsapp = whatsappCliente(c.telefono, `Hola ${String(c.nombre || "").split(" ")[0]}, te escribimos de R.A.P.E.L por tu cuenta Taller/Comercio.`);
              return (
                <li key={c._id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                  <div className="text-sm">
                    <p className="font-semibold text-slate-900">{s.empresa || c.nombre || c.email}</p>
                    <p className="text-slate-600">{[c.nombre, c.email, c.telefono, s.cuit ? `CUIT ${s.cuit}` : ""].filter(Boolean).join(" · ")}</p>
                    {s.fecha && <p className="text-xs text-slate-500">Pidió el {fechaCorta(s.fecha)}</p>}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {whatsapp && <a href={whatsapp} target="_blank" rel="noopener noreferrer" className="btn btn-fantasma btn-sm">WhatsApp</a>}
                    <button type="button" className="btn btn-primario btn-sm" onClick={() => cambiarTipo(c, "B2B")}>Aprobar</button>
                    <button type="button" className="btn btn-fantasma btn-sm" onClick={() => rechazar(c)}>Rechazar</button>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        <input value={filtro.texto} onChange={(e) => setFiltro({ ...filtro, texto: e.target.value })} placeholder="Buscar por nombre, email, empresa o provincia" className="campo w-full max-w-sm text-sm" />
        <select value={filtro.estado} onChange={(e) => setFiltro({ ...filtro, estado: e.target.value })} className="campo text-sm" aria-label="Estado">
          <option value="">Todos los estados</option>
          {ESTADOS_CLIENTE.map(([k]) => <option key={k} value={k}>{ETIQUETA[k]}</option>)}
        </select>
      </div>
      <section className="tarjeta mt-4 overflow-x-auto p-4">
        <table className="w-full min-w-[820px] text-sm">
          <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Cliente</th><th>Tipo</th><th>Provincia</th><th className="text-right">Pedidos</th><th>Último</th><th>Estado</th><th></th></tr></thead>
          <tbody>
            {visibles.map((c) => (
              <tr key={c._id} className={`border-b border-slate-100 ${c.activo ? "" : "bg-slate-50 text-slate-500"}`}>
                <td className="py-1.5"><span className="font-medium text-slate-900">{c.nombre || c.empresa || "—"}</span><span className="block text-xs">{c.email}{c.telefono ? ` · ${c.telefono}` : ""}</span>{c.nota_estado ? <span className="block text-xs text-amber-700">{c.nota_estado}</span> : null}</td>
                <td>
                  {c.rol === "ADMIN" ? "Admin" : (
                    <>
                      <span className={`rounded-full px-2 py-0.5 text-xs ${c.tipo === "B2B" ? "bg-sky-100 text-sky-800" : "bg-slate-100 text-slate-700"}`}>{tipoCliente(c.tipo)}</span>
                      {c.tipo === "B2B" && c.empresa ? <span className="block text-xs text-slate-500">{c.empresa}</span> : null}
                      <button type="button" className="mt-1 block text-xs font-semibold text-[#243f8c] hover:underline" onClick={() => cambiarTipo(c, c.tipo === "B2B" ? "B2C" : "B2B")}>
                        {c.tipo === "B2B" ? "Pasar a Particular" : "Pasar a Taller/Comercio"}
                      </button>
                    </>
                  )}
                </td>
                <td>{c.provincia || "—"}</td>
                <td className="text-right">{c.pedidos}</td>
                <td>{c.ultimo_pedido ? fechaCorta(c.ultimo_pedido) : "—"}</td>
                <td>
                  {c.rol === "ADMIN" ? "—" : (
                    <select value={c.estado_cliente} onChange={(e) => cambiarEstado(c, e.target.value)} className="campo text-sm" aria-label={`Estado de ${c.email}`}>
                      {ESTADOS_CLIENTE.map(([k]) => <option key={k} value={k}>{ETIQUETA[k]}</option>)}
                    </select>
                  )}
                </td>
                <td className="whitespace-nowrap text-right">
                  {c.rol !== "ADMIN" && <a href={rutaCuentaCliente(c.email)} title="Cuenta corriente: activar, límite, plazo, pagos y estado de cuenta" className="btn btn-fantasma btn-sm mr-1">Cta. cte.</a>}
                  {c.rol !== "ADMIN" && c.activo && <button type="button" className="btn btn-fantasma btn-sm" onClick={() => cambiarEstado(c, "INACTIVO")}>Desactivar</button>}
                  {c.rol !== "ADMIN" && !c.activo && <button type="button" className="btn btn-fantasma btn-sm" onClick={() => cambiarEstado(c, "ACTIVO")}>Reactivar</button>}
                  {c.rol !== "ADMIN" && c.pedidos === 0 && <button type="button" className="btn btn-peligro btn-sm ml-1" onClick={() => borrar(c)}>Borrar</button>}
                </td>
              </tr>
            ))}
            {!visibles.length && <tr><td colSpan={7} className="py-3 text-slate-500">{cargado ? "Sin clientes para mostrar." : "Cargando clientes…"}</td></tr>}
          </tbody>
        </table>
      </section>
    </main>
  );
}
