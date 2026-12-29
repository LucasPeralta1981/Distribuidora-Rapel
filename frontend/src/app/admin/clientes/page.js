"use client";
import { useCallback, useMemo, useState } from "react";
import { pedidoAdmin } from "../../../lib/admin";
import { ESTADOS_CLIENTE, estadoSinAcceso, fechaCorta } from "../../../lib/etapa2.mjs";
import { normalizarTexto } from "../../../lib/catalogo.mjs";
import { AvisoAdmin, EncabezadoAdmin, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";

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

  async function borrar(cliente) {
    const confirmacion = window.prompt(`Borrado DEFINITIVO de ${cliente.email} (no tiene pedidos). Escribí su email para confirmar:`, "");
    if (confirmacion === null) return;
    const r = await pedidoAdmin(`/clientes/${encodeURIComponent(cliente.email)}?confirmar=${encodeURIComponent(confirmacion)}`, { method: "DELETE" });
    setAviso(r.ok ? { tipo: "ok", texto: "Cliente borrado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo borrar.") });
    cargar();
  }

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin titulo="Clientes" descripcion="Estados de cada cliente. Inactivo o bloqueado: no puede ingresar ni comprar, y se conserva todo su historial. Solo se puede borrar un cliente sin pedidos. Las cuentas nuevas se abren desde Pedidos → pestaña Clientes → Abrir cuenta de cliente. Para aprobar un mayorista elegí el estado Mayorista: pasa a comprar con precios mayoristas." />
      <AvisoAdmin aviso={aviso} />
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
                <td>{c.rol === "ADMIN" ? "Admin" : c.tipo === "B2B" ? "Mayorista" : "Minorista"}</td>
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
