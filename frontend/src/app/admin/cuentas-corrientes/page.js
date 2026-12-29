"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { descargarAdmin, pedidoAdmin } from "../../../lib/admin";
import { normalizarTexto } from "../../../lib/catalogo.mjs";
import {
  MEDIOS_COBRANZA,
  PLAZO_POR_DEFECTO,
  cuerpoCobranza,
  cuerpoConfiguracion,
  estadoCuenta,
  pesos,
  textoSaldo,
  textoVencimiento,
} from "../../../lib/cuentaCorriente.mjs";
import { idCorto, rutaFichaPedido } from "../../../lib/bandejaHoy.mjs";
import { AvisoAdmin, EncabezadoAdmin, Tarjeta, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";

const ZONA = "America/Argentina/Buenos_Aires";
const fecha = (iso) => (iso ? new Date(iso).toLocaleDateString("es-AR", { timeZone: ZONA }) : "—");

export default function CuentasCorrientesPage() {
  const [datos, setDatos] = useState(null);
  const [filtro, setFiltro] = useState("");
  const [elegido, setElegido] = useState("");
  const [aviso, setAviso] = useState(null);

  const cargar = useCallback(async () => {
    const r = await pedidoAdmin("/cuenta-corriente/admin/cuentas");
    if (r.ok) setDatos(r.datos);
    else setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudieron cargar las cuentas corrientes.") });
  }, []);
  useCargaAdmin(cargar);

  // Enlace directo desde Clientes o la ficha del pedido: ?cliente=email
  useEffect(() => {
    const email = new URLSearchParams(window.location.search).get("cliente");
    if (email) {
      const id = window.setTimeout(() => setElegido(email.toLowerCase()), 0);
      return () => window.clearTimeout(id);
    }
    return undefined;
  }, []);

  const cuentas = useMemo(() => {
    const q = normalizarTexto(filtro);
    return (datos?.cuentas || []).filter((c) => !q || normalizarTexto(`${c.nombre} ${c.empresa} ${c.email}`).includes(q));
  }, [datos, filtro]);
  const totales = datos?.totales || {};

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin
        titulo="Cuentas corrientes"
        descripcion="La cuenta corriente está apagada para todos: activala cliente por cliente con un límite de crédito y un plazo de pago. Los pedidos a cuenta se preparan sin esperar el pago y vencen según el plazo. Los pagos se aplican a las compras más viejas primero."
      />
      <AvisoAdmin aviso={aviso} />

      <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tarjeta etiqueta="Te deben en total" valor={pesos(totales.saldo)} />
        <Tarjeta etiqueta="Vencido" valor={pesos(totales.vencido)} destacado={Number(totales.vencido) > 0} />
        <Tarjeta etiqueta="Por vencer" valor={pesos(totales.por_vencer)} />
        <Tarjeta etiqueta="Cuentas activas" valor={totales.habilitadas ?? "…"} />
      </div>

      <HabilitarCliente alListo={(email) => { setElegido(email); cargar(); }} setAviso={setAviso} />

      <div className="mt-4 grid gap-4 lg:grid-cols-[1fr_1.15fr]">
        <section className="tarjeta overflow-x-auto p-4">
          <input value={filtro} onChange={(e) => setFiltro(e.target.value)} placeholder="Buscar cliente" className="campo mb-3 w-full max-w-sm text-sm" />
          <table className="w-full min-w-[560px] text-sm">
            <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Cliente</th><th>Estado</th><th className="text-right">Saldo</th><th className="text-right">Vencido</th><th className="text-right">Disponible</th></tr></thead>
            <tbody>
              {cuentas.map((c) => {
                const estado = estadoCuenta(c);
                return (
                  <tr key={c.email} onClick={() => setElegido(c.email)} className={`cursor-pointer border-b border-slate-100 hover:bg-slate-50 ${elegido === c.email ? "bg-blue-50" : ""}`}>
                    <td className="py-2"><span className="font-medium text-slate-900">{c.empresa || c.nombre || c.email}</span><span className="block text-xs text-slate-500">{c.email}</span></td>
                    <td><span className={`rounded-full px-2 py-0.5 text-xs ${estado.color}`}>{estado.texto}</span></td>
                    <td className="text-right font-medium">{pesos(c.saldo)}</td>
                    <td className={`text-right ${Number(c.vencido) > 0 ? "font-semibold text-red-700" : "text-slate-400"}`}>{pesos(c.vencido)}</td>
                    <td className="text-right">{pesos(c.disponible)}</td>
                  </tr>
                );
              })}
              {!cuentas.length && <tr><td colSpan={5} className="py-3 text-slate-500">{datos ? "Todavía no hay cuentas corrientes. Activá la primera arriba o desde Clientes." : "Cargando…"}</td></tr>}
            </tbody>
          </table>
        </section>
        {elegido ? <DetalleCuenta key={elegido} email={elegido} alCambiar={cargar} setAviso={setAviso} /> : (
          <section className="tarjeta p-6 text-sm text-slate-500">Elegí un cliente de la lista para ver su cuenta, registrar un pago o descargar el estado de cuenta.</section>
        )}
      </div>
    </main>
  );
}

function HabilitarCliente({ alListo, setAviso }) {
  const [email, setEmail] = useState("");
  return (
    <form
      className="mt-4 flex flex-wrap items-end gap-2 rounded-xl border border-slate-200 bg-white p-3"
      onSubmit={(e) => { e.preventDefault(); if (email.trim()) alListo(email.trim().toLowerCase()); else setAviso({ tipo: "error", texto: "Escribí el email del cliente." }); }}
    >
      <label className="text-sm font-medium text-slate-700">Abrir la cuenta de un cliente (email)
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="cliente@ejemplo.com" className="campo mt-1 block w-72 text-sm" />
      </label>
      <button type="submit" className="btn btn-secundario btn-sm">Abrir</button>
      <span className="text-xs text-slate-500">También desde Clientes → «Cta. cte.»</span>
    </form>
  );
}

function DetalleCuenta({ email, alCambiar, setAviso }) {
  const [cuenta, setCuenta] = useState(null);
  const [error, setError] = useState("");
  const [config, setConfig] = useState({ habilitada: false, limite: "", plazo: String(PLAZO_POR_DEFECTO) });
  const [cobro, setCobro] = useState({ monto: "", medio: "EFECTIVO", referencia: "" });
  const [ocupado, setOcupado] = useState("");

  const cargar = useCallback(async () => {
    const r = await pedidoAdmin(`/cuenta-corriente/admin/cliente/${encodeURIComponent(email)}`);
    if (!r.ok) { setError(errorAdmin(r, "No se pudo abrir la cuenta.")); return; }
    setError("");
    setCuenta(r.datos);
    setConfig({ habilitada: Boolean(r.datos.marcada), limite: r.datos.limite_credito ? String(r.datos.limite_credito) : "", plazo: String(r.datos.plazo_dias ?? PLAZO_POR_DEFECTO) });
  }, [email]);
  useEffect(() => { const id = window.setTimeout(cargar, 0); return () => window.clearTimeout(id); }, [cargar]);

  async function guardarConfig(e) {
    e.preventDefault();
    const armado = cuerpoConfiguracion(config);
    if (armado.error) { setAviso({ tipo: "error", texto: armado.error }); return; }
    const cambioLimite = cuenta && Number(cuenta.limite_credito) !== armado.cuerpo.limite_credito;
    let motivo = "";
    if (cambioLimite || cuenta?.marcada !== armado.cuerpo.habilitada) {
      const r = window.prompt("Motivo del cambio (opcional, queda en Auditoría):", "");
      if (r === null) return;
      motivo = r;
    }
    setOcupado("config");
    const r = await pedidoAdmin(`/cuenta-corriente/admin/cliente/${encodeURIComponent(email)}/configuracion`, { method: "PUT", body: JSON.stringify({ ...armado.cuerpo, motivo }) });
    setOcupado("");
    setAviso(r.ok ? { tipo: "ok", texto: armado.cuerpo.habilitada ? "Cuenta corriente activa: el cliente ya la puede usar en el checkout." : "Cuenta corriente pausada: no puede comprar a cuenta; el saldo se mantiene." } : { tipo: "error", texto: errorAdmin(r, "No se pudo guardar.") });
    if (r.ok) { cargar(); alCambiar(); }
  }

  async function cobrar(e) {
    e.preventDefault();
    const armado = cuerpoCobranza(cobro);
    if (armado.error) { setAviso({ tipo: "error", texto: armado.error }); return; }
    if (!window.confirm(`¿Registrar un pago de ${pesos(armado.cuerpo.monto)} de ${cuenta?.empresa || cuenta?.nombre || email}? Se aplica a las compras más viejas primero.`)) return;
    setOcupado("cobro");
    const r = await pedidoAdmin(`/cuenta-corriente/admin/cliente/${encodeURIComponent(email)}/cobranza`, { method: "POST", body: JSON.stringify(armado.cuerpo) });
    setOcupado("");
    if (!r.ok) { setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo registrar el pago.") }); return; }
    const aplicado = (r.datos.imputaciones || []).map((i) => `#${idCorto(i.pedido_id)} ${pesos(i.monto)}`).join(", ");
    setAviso({ tipo: "ok", texto: `Pago registrado. ${aplicado ? `Aplicado a: ${aplicado}.` : ""}${Number(r.datos.a_favor) > 0 ? ` Quedan ${pesos(r.datos.a_favor)} a favor.` : ""} ${textoSaldo(r.datos.saldo)}.` });
    setCobro({ monto: "", medio: cobro.medio, referencia: "" });
    cargar();
    alCambiar();
  }

  async function ajuste() {
    const valor = window.prompt("Ajuste manual: positivo = cargo (ej. 2500), negativo = a favor del cliente (ej. -1000).", "");
    if (valor === null) return;
    const numero = Number(String(valor).replace(/\./g, "").replace(",", "."));
    if (!Number.isFinite(numero) || !numero) { setAviso({ tipo: "error", texto: "Poné un importe distinto de cero." }); return; }
    const motivo = window.prompt("Motivo (obligatorio, queda en el estado de cuenta y en Auditoría):", "");
    if (motivo === null) return;
    const r = await pedidoAdmin(`/cuenta-corriente/admin/cliente/${encodeURIComponent(email)}/ajuste`, { method: "POST", body: JSON.stringify({ ajuste: numero, motivo }) });
    setAviso(r.ok ? { tipo: "ok", texto: "Ajuste registrado." } : { tipo: "error", texto: errorAdmin(r, "No se pudo registrar el ajuste.") });
    if (r.ok) { cargar(); alCambiar(); }
  }

  async function pdf() {
    const fallo = await descargarAdmin(`/cuenta-corriente/admin/cliente/${encodeURIComponent(email)}/pdf`, `estado-de-cuenta-${email.split("@")[0]}.pdf`);
    if (fallo) setAviso({ tipo: "error", texto: fallo });
  }

  async function whatsapp() {
    const r = await pedidoAdmin(`/cuenta-corriente/admin/cliente/${encodeURIComponent(email)}/whatsapp`);
    if (!r.ok) { setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo armar el mensaje.") }); return; }
    window.open(r.datos.url, "_blank", "noopener,noreferrer");
    if (!r.datos.con_numero) setAviso({ tipo: "ok", texto: "El cliente no tiene teléfono cargado: elegí el contacto en WhatsApp. Adjuntá el PDF descargado." });
  }

  if (error) return <section className="tarjeta p-6 text-sm text-red-700">{error}</section>;
  if (!cuenta) return <section className="tarjeta p-6 text-sm text-slate-500">Cargando cuenta…</section>;
  const estado = estadoCuenta(cuenta);
  const pendientes = cuenta.pedidos_pendientes || [];
  const movimientos = [...(cuenta.movimientos || [])].reverse();

  return (
    <section className="space-y-4">
      <div className="tarjeta p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900">{cuenta.empresa || cuenta.nombre || cuenta.email}</h2>
            <p className="text-sm text-slate-500">{[cuenta.nombre, cuenta.email, cuenta.telefono].filter(Boolean).join(" · ")}</p>
          </div>
          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${estado.color}`}>{estado.texto}</span>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
          <p><span className="block text-xs text-slate-500">Saldo</span><strong>{textoSaldo(cuenta.saldo)}</strong></p>
          <p><span className="block text-xs text-slate-500">Vencido</span><strong className={Number(cuenta.vencido) > 0 ? "text-red-700" : ""}>{pesos(cuenta.vencido)}</strong></p>
          <p><span className="block text-xs text-slate-500">Límite</span><strong>{pesos(cuenta.limite_credito)}</strong></p>
          <p><span className="block text-xs text-slate-500">Disponible</span><strong>{pesos(cuenta.disponible)}</strong></p>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" onClick={pdf} className="btn btn-secundario btn-sm">Descargar estado de cuenta (PDF)</button>
          <button type="button" onClick={whatsapp} className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-emerald-700">Mandar por WhatsApp</button>
          <button type="button" onClick={ajuste} className="btn btn-fantasma btn-sm">Ajuste manual</button>
        </div>
      </div>

      <form onSubmit={cobrar} className="tarjeta p-4">
        <h3 className="font-semibold text-slate-900">Registrar un pago</h3>
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <label className="text-sm">Importe
            <input inputMode="decimal" value={cobro.monto} onChange={(e) => setCobro({ ...cobro, monto: e.target.value })} placeholder="0,00" className="campo mt-1 block w-36 text-sm" />
          </label>
          {Number(cuenta.saldo) > 0 && <button type="button" className="btn btn-fantasma btn-sm" onClick={() => setCobro({ ...cobro, monto: String(cuenta.saldo).replace(".", ",") })}>Todo ({pesos(cuenta.saldo)})</button>}
          <label className="text-sm">Medio
            <select value={cobro.medio} onChange={(e) => setCobro({ ...cobro, medio: e.target.value })} className="campo mt-1 block text-sm">
              {MEDIOS_COBRANZA.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
            </select>
          </label>
          <label className="text-sm">Referencia (opcional)
            <input value={cobro.referencia} onChange={(e) => setCobro({ ...cobro, referencia: e.target.value })} placeholder="N° de transferencia, recibo…" className="campo mt-1 block w-56 text-sm" />
          </label>
          <button type="submit" disabled={ocupado === "cobro"} className="btn btn-primario btn-sm">{ocupado === "cobro" ? "Guardando…" : "Registrar pago"}</button>
        </div>
        <p className="mt-1 text-xs text-slate-500">Se aplica a las compras más viejas primero. Si paga de más, queda saldo a favor.</p>
      </form>

      <form onSubmit={guardarConfig} className="tarjeta p-4">
        <h3 className="font-semibold text-slate-900">Habilitación</h3>
        <div className="mt-2 flex flex-wrap items-end gap-3">
          <label className="flex items-center gap-2 text-sm font-medium">
            <input type="checkbox" checked={config.habilitada} onChange={(e) => setConfig({ ...config, habilitada: e.target.checked })} className="h-4 w-4 accent-[#243f8c]" />
            Puede comprar a cuenta corriente
          </label>
          <label className="text-sm">Límite de crédito ($)
            <input inputMode="decimal" value={config.limite} onChange={(e) => setConfig({ ...config, limite: e.target.value })} className="campo mt-1 block w-40 text-sm" />
          </label>
          <label className="text-sm">Plazo de pago (días)
            <input type="number" min="0" max="365" value={config.plazo} onChange={(e) => setConfig({ ...config, plazo: e.target.value })} className="campo mt-1 block w-24 text-sm" />
          </label>
          <button type="submit" disabled={ocupado === "config"} className="btn btn-secundario btn-sm">{ocupado === "config" ? "Guardando…" : "Guardar"}</button>
        </div>
        <p className="mt-1 text-xs text-slate-500">Destildar pausa las compras nuevas a cuenta; el saldo y los vencimientos quedan. Clientes morosos, inactivos o bloqueados no pueden usarla.</p>
      </form>

      <div className="tarjeta p-4">
        <h3 className="font-semibold text-slate-900">Compras pendientes de pago</h3>
        {pendientes.length ? (
          <ul className="mt-2 divide-y divide-slate-100 text-sm">
            {pendientes.map((p) => (
              <li key={p.pedido_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span><Link href={rutaFichaPedido(p.pedido_id)} className="font-mono font-semibold text-[#243f8c] hover:underline">#{idCorto(p.pedido_id)}</Link> · {fecha(p.fecha)} · total {pesos(p.total)}</span>
                <span className="flex items-center gap-2"><strong>{pesos(p.pendiente)}</strong><span className={`rounded px-1.5 py-0.5 text-xs ${p.vencido ? "bg-red-100 text-red-800" : "bg-slate-100 text-slate-600"}`}>{textoVencimiento(p)} · {fecha(p.vencimiento)}</span></span>
              </li>
            ))}
          </ul>
        ) : <p className="mt-2 text-sm text-slate-500">No debe compras.</p>}
      </div>

      <div className="tarjeta overflow-x-auto p-4">
        <h3 className="font-semibold text-slate-900">Movimientos</h3>
        {movimientos.length ? (
          <table className="mt-2 w-full min-w-[520px] text-sm">
            <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-1.5">Fecha</th><th>Concepto</th><th className="text-right">Debe</th><th className="text-right">Haber</th><th className="text-right">Saldo</th></tr></thead>
            <tbody>
              {movimientos.map((m) => (
                <tr key={m._id} className="border-b border-slate-100">
                  <td className="py-1.5">{fecha(m.fecha)}</td>
                  <td>{m.detalle || m.tipo_texto}{m.medio_pago ? <span className="text-xs text-slate-500"> · {String(m.medio_pago).toLowerCase().replace("_", " ")}</span> : null}{m.referencia ? <span className="text-xs text-slate-500"> · ref. {m.referencia}</span> : null}</td>
                  <td className="text-right">{m.debe ? pesos(m.debe) : ""}</td>
                  <td className="text-right text-emerald-700">{m.haber ? pesos(m.haber) : ""}</td>
                  <td className="text-right font-medium">{pesos(m.saldo)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="mt-2 text-sm text-slate-500">Todavía no hay movimientos.</p>}
      </div>
    </section>
  );
}
