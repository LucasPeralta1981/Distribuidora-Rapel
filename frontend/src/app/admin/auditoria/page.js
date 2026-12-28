"use client";
import { useCallback, useState } from "react";
import { pedidoAdmin } from "../../../lib/admin";
import { fechaHora, resumenCambio } from "../../../lib/etapa2.mjs";
import { AvisoAdmin, EncabezadoAdmin, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";

const ENTIDADES = [
  ["", "Todo"], ["precio", "Precios"], ["producto", "Productos"], ["pedido", "Pedidos"], ["cliente", "Clientes"],
  ["descuento", "Descuentos y cupones"], ["gasto", "Gastos"], ["proveedor", "Proveedores"],
  ["oferta_proveedor", "Ofertas de proveedor"], ["serial", "Seriales"], ["sincronizacion", "Sincronización"],
];
const POR_PAGINA = 100;

export default function AuditoriaPage() {
  const [filtro, setFiltro] = useState({ entidad: "", usuario: "", referencia: "", desde: "", hasta: "" });
  const [pagina, setPagina] = useState(0);
  const [datos, setDatos] = useState(null);
  const [abierta, setAbierta] = useState(null);
  const [aviso, setAviso] = useState(null);

  const cargar = useCallback(async () => {
    const consulta = new URLSearchParams({ limite: String(POR_PAGINA), saltar: String(pagina * POR_PAGINA) });
    Object.entries(filtro).forEach(([k, v]) => v && consulta.set(k, v));
    const r = await pedidoAdmin(`/auditoria/?${consulta}`);
    if (r.ok) {
      setDatos(r.datos);
      setAviso(null);
    } else setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo cargar la auditoría.") });
  }, [filtro, pagina]);
  useCargaAdmin(cargar);

  const campo = (clave) => (e) => { setPagina(0); setFiltro({ ...filtro, [clave]: e.target.value }); };
  const total = datos?.total || 0;

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin titulo="Auditoría interna" descripcion="Cada cambio hecho desde el panel: quién, cuándo y qué cambió (antes → después). Solo la ven los administradores." />
      <AvisoAdmin aviso={aviso} />
      <div className="mt-4 flex flex-wrap gap-2 text-sm">
        <select value={filtro.entidad} onChange={campo("entidad")} className="campo text-sm" aria-label="Qué">
          {ENTIDADES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <input value={filtro.usuario} onChange={campo("usuario")} placeholder="Usuario" className="campo text-sm" />
        <input value={filtro.referencia} onChange={campo("referencia")} placeholder="Código / email / pedido" className="campo text-sm" />
        <input type="date" value={filtro.desde} onChange={campo("desde")} className="campo text-sm" aria-label="Desde" />
        <input type="date" value={filtro.hasta} onChange={campo("hasta")} className="campo text-sm" aria-label="Hasta" />
      </div>
      <section className="tarjeta mt-4 overflow-x-auto p-4">
        <table className="w-full min-w-[860px] text-sm">
          <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Cuándo</th><th>Quién</th><th>Qué</th><th>Referencia</th><th>Cambio</th></tr></thead>
          <tbody>
            {(datos?.filas || []).map((f) => (
              <tr key={f._id} className="border-b border-slate-100 align-top">
                <td className="whitespace-nowrap py-1.5">{fechaHora(f.fecha)}</td>
                <td>{f.usuario}</td>
                <td><span className="font-medium">{f.entidad}</span><span className="block text-xs text-slate-500">{f.accion}</span></td>
                <td className="font-mono text-xs">{f.referencia || "—"}</td>
                <td className="text-xs">
                  <button type="button" className="text-left hover:underline" onClick={() => setAbierta(abierta === f._id ? null : f._id)}>{resumenCambio(f)}</button>
                  {abierta === f._id && (
                    <pre className="mt-1 max-h-64 overflow-auto rounded bg-slate-50 p-2 text-[11px]">{JSON.stringify({ antes: f.antes, despues: f.despues, extra: f.extra }, null, 2)}</pre>
                  )}
                </td>
              </tr>
            ))}
            {datos && !datos.filas.length && <tr><td colSpan={5} className="py-3 text-slate-500">Sin cambios registrados con ese filtro.</td></tr>}
          </tbody>
        </table>
        <div className="mt-3 flex items-center justify-between text-sm text-slate-600">
          <span>{total} registro(s)</span>
          <span className="space-x-2">
            <button type="button" className="btn btn-fantasma btn-sm" disabled={pagina === 0} onClick={() => setPagina(pagina - 1)}>Anteriores</button>
            <button type="button" className="btn btn-fantasma btn-sm" disabled={(pagina + 1) * POR_PAGINA >= total} onClick={() => setPagina(pagina + 1)}>Siguientes</button>
          </span>
        </div>
      </section>
    </main>
  );
}
