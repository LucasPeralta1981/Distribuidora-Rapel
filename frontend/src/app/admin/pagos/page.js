"use client";
import { useCallback, useState } from "react";
import { API_URL } from "../../../lib/api";
import { pedidoAdmin } from "../../../lib/admin";
import { fechaHora, pesos, resumenCambio } from "../../../lib/etapa2.mjs";
import { etiquetaIntegridad, motivoValido, nivelRiesgo, nombreMedio } from "../../../lib/etapa4.mjs";
import { AvisoAdmin, EncabezadoAdmin, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";

const MEDIOS = ["MERCADOPAGO", "TRANSFERENCIA", "EFECTIVO", "CUENTA_CORRIENTE"];
const CAMPOS_ANTIFRAUDE = [
  ["monto_alto", "Monto alto ($)"],
  ["umbral_revision", "Puntaje para revisar (1-100)"],
  ["verificacion_email_monto", "Pedir email verificado en el 1.er pago online mayor a ($, 0 = apagado)"],
  ["dias_cuenta_nueva", "Cuenta nueva (días)"],
  ["max_pagos_fallidos", "Pagos rechazados en 7 días"],
  ["max_pedidos_ventana", "Pedidos seguidos"],
  ["ventana_minutos", "…en minutos"],
];

function pedirMotivo(texto) {
  const motivo = window.prompt(`${texto}\n\nMotivo (obligatorio, queda en Auditoría):`);
  if (motivo === null) return null;
  if (!motivoValido(motivo)) {
    window.alert("El motivo debe tener al menos 5 caracteres.");
    return null;
  }
  return motivo.trim();
}

export default function PagosSeguridadPage() {
  const [config, setConfig] = useState(null);
  const [revision, setRevision] = useState([]);
  const [comprobantes, setComprobantes] = useState([]);
  const [cuentas, setCuentas] = useState([]);
  const [sensibles, setSensibles] = useState([]);
  const [integridad, setIntegridad] = useState(null);
  const [aviso, setAviso] = useState(null);
  const [guardando, setGuardando] = useState(false);

  const cargar = useCallback(async () => {
    const [c, r, comp, cc, s] = await Promise.all([
      pedidoAdmin("/seguridad/configuracion"),
      pedidoAdmin("/seguridad/revision"),
      pedidoAdmin("/seguridad/comprobantes"),
      pedidoAdmin("/seguridad/cuentas-corrientes"),
      pedidoAdmin("/seguridad/acciones-sensibles"),
    ]);
    if (!c.ok) {
      setAviso({ tipo: "error", texto: errorAdmin(c, "No se pudo cargar la configuración.") });
      return;
    }
    setConfig(c.datos);
    setRevision(r.ok ? r.datos : []);
    setComprobantes(comp.ok ? comp.datos : []);
    setCuentas(cc.ok ? cc.datos : []);
    setSensibles(s.ok ? s.datos : []);
  }, []);
  useCargaAdmin(cargar);

  const cambiarMedio = (medio, campo, valor) =>
    setConfig({ ...config, medios: { ...config.medios, [medio]: { ...config.medios[medio], [campo]: valor } } });
  const cambiarAntifraude = (campo, valor) =>
    setConfig({ ...config, antifraude: { ...config.antifraude, [campo]: valor } });

  async function guardar() {
    setGuardando(true);
    const antifraude = { ...config.antifraude };
    for (const [campo] of CAMPOS_ANTIFRAUDE) antifraude[campo] = Number(antifraude[campo]);
    const r = await pedidoAdmin("/seguridad/configuracion", {
      method: "PATCH",
      body: JSON.stringify({ medios: config.medios, antifraude }),
    });
    setGuardando(false);
    if (r.ok) {
      setConfig(r.datos);
      setAviso({ tipo: "exito", texto: "Configuración guardada (queda en Auditoría)." });
    } else setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo guardar.") });
  }

  async function accion(ruta, cuerpo, exito, metodo = "POST") {
    const r = await pedidoAdmin(ruta, { method: metodo, body: JSON.stringify(cuerpo) });
    setAviso(r.ok ? { tipo: "exito", texto: exito } : { tipo: "error", texto: errorAdmin(r, "No se pudo completar.") });
    if (r.ok) cargar();
  }

  const decidir = (pedido, decision) => {
    const motivo = pedirMotivo(decision === "aprobar" ? "Aprobar el pedido marcado para revisar" : "Cancelar el pedido (devuelve el stock)");
    if (motivo) accion(`/seguridad/pedidos/${pedido._id}/${decision}`, { motivo }, decision === "aprobar" ? "Pedido aprobado." : "Pedido cancelado.");
  };

  const marcarPagado = (pedido) => {
    const motivo = pedirMotivo(`Marcar pagado el pedido ${pedido._id} por ${pesos(pedido.total)}`);
    if (motivo) accion(`/admin/pedido/${pedido._id}/registrar-pago`, { medio: "TRANSFERENCIA", nota: motivo }, "Pago registrado y facturado.", "PUT");
  };

  const rechazarComprobante = (pedido) => {
    const motivo = pedirMotivo("Rechazar el comprobante (el cliente puede subir otro)");
    if (motivo) accion(`/seguridad/comprobantes/${pedido._id}/rechazar`, { motivo }, "Comprobante rechazado.");
  };

  async function verComprobante(pedido) {
    const token = window.localStorage.getItem("token") || "";
    const r = await fetch(`${API_URL}/pagos/comprobante/${pedido._id}/archivo`, { headers: { Authorization: `Bearer ${token}` } });
    if (!r.ok) {
      setAviso({ tipo: "error", texto: "No se pudo abrir el comprobante." });
      return;
    }
    const url = URL.createObjectURL(await r.blob());
    window.open(url, "_blank", "noopener");
    window.setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  const editarCuenta = (cuenta) => {
    const limite = window.prompt(`Límite de crédito para ${cuenta.email}`, String(cuenta.limite_credito));
    if (limite === null) return;
    const ajuste = window.prompt("Ajuste de saldo (negativo = pago recibido, positivo = cargo). Vacío = sin cambio", "");
    if (ajuste === null) return;
    const habilitada = window.confirm("¿Habilitar cuenta corriente para este cliente? (Aceptar = sí, Cancelar = no)");
    const motivo = pedirMotivo("Cambio de cuenta corriente");
    if (!motivo) return;
    const cuerpo = { habilitada, limite_credito: Number(limite) || 0, motivo };
    if (ajuste.trim()) cuerpo.ajuste_saldo = Number(ajuste);
    accion(`/seguridad/cuentas-corrientes/${encodeURIComponent(cuenta.email)}`, cuerpo, "Cuenta corriente actualizada.", "PATCH");
  };

  async function revisarIntegridad() {
    const r = await pedidoAdmin("/seguridad/integridad");
    if (r.ok) setIntegridad(r.datos);
    else setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo revisar.") });
  }

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
      <EncabezadoAdmin
        titulo="Pagos y seguridad"
        descripcion="Medios de pago del checkout, antifraude (marca pedidos para revisar sin frenar la compra), comprobantes de transferencia, cuentas corrientes y control interno."
      />
      <AvisoAdmin aviso={aviso} />

      {config && (
        <section className="tarjeta space-y-4 p-4">
          <h2 className="text-lg font-bold">Medios de pago</h2>
          <p className="text-xs text-slate-500">
            Mercado Pago: {config.mercadopago_configurado ? "configurado" : "sin configurar (no se muestra en el checkout)"} ·
            Webhook: {config.webhook_configurado ? "con firma" : "sin MP_WEBHOOK_SECRET"} ·
            Email: {config.email_configurado ? "configurado" : "sin SMTP (verificación de email apagada)"}
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            {MEDIOS.map((medio) => {
              const datos = config.medios[medio] || {};
              return (
                <div key={medio} className="rounded-lg border border-slate-200 p-3 text-sm">
                  <label className="flex items-center gap-2 font-semibold">
                    <input type="checkbox" checked={!!datos.activo} onChange={(e) => cambiarMedio(medio, "activo", e.target.checked)} />
                    {nombreMedio(medio)}
                  </label>
                  <label className="mt-2 block text-xs text-slate-500">Instrucciones para el cliente
                    <textarea value={datos.instrucciones || ""} onChange={(e) => cambiarMedio(medio, "instrucciones", e.target.value)} rows={2} maxLength={1000} className="campo mt-1 w-full text-sm" />
                  </label>
                  {medio === "TRANSFERENCIA" && (
                    <div className="mt-2 grid grid-cols-2 gap-2">
                      {["alias", "cbu", "titular", "cuit", "banco"].map((campo) => (
                        <input key={campo} value={datos[campo] || ""} onChange={(e) => cambiarMedio(medio, campo, e.target.value)} placeholder={campo.toUpperCase()} className="campo text-sm" />
                      ))}
                    </div>
                  )}
                  {medio === "CUENTA_CORRIENTE" && <p className="mt-1 text-xs text-slate-500">Solo lo ven los clientes habilitados abajo, con límite y sin estado moroso/bloqueado.</p>}
                </div>
              );
            })}
          </div>

          <h2 className="pt-2 text-lg font-bold">Antifraude</h2>
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input type="checkbox" checked={!!config.antifraude.activo} onChange={(e) => cambiarAntifraude("activo", e.target.checked)} />
            Calcular puntaje de riesgo en cada pedido (solo marca &quot;revisar&quot;, nunca bloquea)
          </label>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {CAMPOS_ANTIFRAUDE.map(([campo, etiqueta]) => (
              <label key={campo} className="text-xs text-slate-500">{etiqueta}
                <input type="number" min="0" value={config.antifraude[campo] ?? ""} onChange={(e) => cambiarAntifraude(campo, e.target.value)} className="campo mt-1 w-full text-sm" />
              </label>
            ))}
          </div>
          <button type="button" onClick={guardar} disabled={guardando} className="btn btn-primario btn-sm">{guardando ? "Guardando…" : "Guardar configuración"}</button>
        </section>
      )}

      <section className="tarjeta overflow-x-auto p-4">
        <h2 className="text-lg font-bold">Pedidos para revisar ({revision.length})</h2>
        <table className="mt-2 w-full min-w-[760px] text-sm">
          <thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-2">Fecha</th><th>Cliente</th><th>Total</th><th>Medio</th><th>Riesgo</th><th>Motivos</th><th /></tr></thead>
          <tbody>
            {revision.map((p) => {
              const nivel = nivelRiesgo(p.revision?.puntaje);
              return (
                <tr key={p._id} className="border-b border-slate-100 align-top">
                  <td className="whitespace-nowrap py-1.5">{fechaHora(p.fecha)}</td>
                  <td>{p.cliente_email}</td>
                  <td>{pesos(p.total)}</td>
                  <td>{nombreMedio(p.medio_pago)}<span className="block text-xs text-slate-500">{p.estado_pago}</span></td>
                  <td><span className={`rounded px-1.5 py-0.5 text-xs font-semibold ${nivel.clase}`}>{nivel.texto} ({p.revision?.puntaje ?? 0})</span></td>
                  <td className="text-xs">{(p.revision?.motivos || []).join(" · ")}</td>
                  <td className="whitespace-nowrap text-right">
                    <button type="button" onClick={() => decidir(p, "aprobar")} className="btn btn-fantasma btn-sm">Aprobar</button>
                    <button type="button" onClick={() => decidir(p, "cancelar")} className="btn btn-fantasma btn-sm text-red-700">Cancelar</button>
                  </td>
                </tr>
              );
            })}
            {!revision.length && <tr><td colSpan={7} className="py-3 text-slate-500">No hay pedidos para revisar.</td></tr>}
          </tbody>
        </table>
      </section>

      <section className="tarjeta overflow-x-auto p-4">
        <h2 className="text-lg font-bold">Comprobantes de transferencia ({comprobantes.length})</h2>
        <table className="mt-2 w-full min-w-[700px] text-sm">
          <thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-2">Recibido</th><th>Cliente</th><th>Total</th><th>Archivo</th><th /></tr></thead>
          <tbody>
            {comprobantes.map((p) => (
              <tr key={p._id} className="border-b border-slate-100">
                <td className="whitespace-nowrap py-1.5">{fechaHora(p.comprobante?.fecha)}</td>
                <td>{p.cliente_email}</td>
                <td>{pesos(p.total)}</td>
                <td><button type="button" onClick={() => verComprobante(p)} className="text-[#28499a] hover:underline">{p.comprobante?.nombre || "Ver"}</button></td>
                <td className="whitespace-nowrap text-right">
                  <button type="button" onClick={() => marcarPagado(p)} className="btn btn-fantasma btn-sm">Marcar pagado</button>
                  <button type="button" onClick={() => rechazarComprobante(p)} className="btn btn-fantasma btn-sm text-red-700">Rechazar</button>
                </td>
              </tr>
            ))}
            {!comprobantes.length && <tr><td colSpan={5} className="py-3 text-slate-500">No hay comprobantes pendientes.</td></tr>}
          </tbody>
        </table>
      </section>

      <section className="tarjeta overflow-x-auto p-4">
        <h2 className="text-lg font-bold">Cuentas corrientes (mayoristas)</h2>
        <table className="mt-2 w-full min-w-[700px] text-sm">
          <thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-2">Cliente</th><th>Estado</th><th>Habilitada</th><th>Límite</th><th>Saldo</th><th>Disponible</th><th /></tr></thead>
          <tbody>
            {cuentas.map((c) => (
              <tr key={c.email} className="border-b border-slate-100">
                <td className="py-1.5">{c.nombre || c.empresa || c.email}<span className="block text-xs text-slate-500">{c.email}</span></td>
                <td>{c.estado_cliente || "—"}</td>
                <td>{c.habilitada ? "Sí" : c.marcada ? "Marcada (sin cupo o morosa)" : "No"}</td>
                <td>{pesos(c.limite_credito)}</td>
                <td className={c.saldo > 0 ? "font-semibold" : ""}>{pesos(c.saldo)}</td>
                <td>{pesos(c.disponible)}</td>
                <td className="text-right"><button type="button" onClick={() => editarCuenta(c)} className="btn btn-fantasma btn-sm">Editar</button></td>
              </tr>
            ))}
            {!cuentas.length && <tr><td colSpan={7} className="py-3 text-slate-500">No hay clientes mayoristas o con cuenta corriente. Marcá un cliente como MAYORISTA en Clientes para verlo acá.</td></tr>}
          </tbody>
        </table>
      </section>

      <section className="tarjeta overflow-x-auto p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-bold">Control interno</h2>
          <button type="button" onClick={revisarIntegridad} className="btn btn-fantasma btn-sm">Revisar integridad de pedidos</button>
        </div>
        {integridad && (
          <div className="mt-2 rounded-lg bg-slate-50 p-3 text-sm">
            {!integridad.sello_activo && <p className="text-amber-700">El sello de importes está apagado (falta JWT_SECRET o SELLO_PEDIDOS_SECRET).</p>}
            <p>Pedidos con importes alterados por fuera del sistema: <strong>{integridad.alterados.length}</strong></p>
            {integridad.alterados.map((p) => <p key={p._id} className="font-mono text-xs text-red-700">{p._id} · {p.cliente_email} · {pesos(p.total)} · {etiquetaIntegridad(p.integridad)}</p>)}
            <p className="mt-1">Pedidos pagados sin registro de pago: <strong>{integridad.pagados_sin_registro.length}</strong></p>
            {integridad.pagados_sin_registro.map((p) => <p key={p._id} className="font-mono text-xs text-red-700">{p._id} · {p.cliente_email} · {pesos(p.total)}</p>)}
          </div>
        )}
        <h3 className="mt-4 font-semibold">Acciones sensibles recientes</h3>
        <table className="mt-2 w-full min-w-[760px] text-sm">
          <thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-2">Cuándo</th><th>Quién</th><th>Acción</th><th>Referencia</th><th>Cambio</th><th>Motivo</th></tr></thead>
          <tbody>
            {sensibles.map((f) => (
              <tr key={f._id} className="border-b border-slate-100 align-top">
                <td className="whitespace-nowrap py-1.5">{fechaHora(f.fecha)}</td>
                <td>{f.usuario}</td>
                <td>{f.entidad}<span className="block text-xs text-slate-500">{f.accion}</span></td>
                <td className="font-mono text-xs">{f.referencia || "—"}</td>
                <td className="text-xs">{resumenCambio(f)}</td>
                <td className="text-xs">{f.motivo || "—"}</td>
              </tr>
            ))}
            {!sensibles.length && <tr><td colSpan={6} className="py-3 text-slate-500">Sin acciones sensibles registradas.</td></tr>}
          </tbody>
        </table>
      </section>
    </main>
  );
}
