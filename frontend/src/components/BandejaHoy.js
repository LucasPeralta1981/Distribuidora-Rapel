"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { esAdminLocal, pedidoAdmin } from "../lib/admin";
import { AvisoAdmin, errorAdmin } from "./PanelAdmin";
import { leerEstadoArca } from "./FacturaArca";
import AccionesPedido from "./AccionesPedido";
import { rutaCuentaCliente } from "../lib/cuentaCorriente.mjs";
import {
  GRUPOS_HOY,
  grupoInicial,
  idCorto,
  mensajeWhatsAppPedido,
  pesosAr,
  rutaFichaPedido,
  textoAntiguedad,
  textoEntrega,
  textoPago,
  tipoCliente,
  urgenciaCobro,
  whatsappCliente,
} from "../lib/bandejaHoy.mjs";

const COLORES = {
  sky: { anillo: "ring-sky-500", numero: "text-sky-700", fondo: "bg-sky-50" },
  emerald: { anillo: "ring-emerald-500", numero: "text-emerald-700", fondo: "bg-emerald-50" },
  amber: { anillo: "ring-amber-500", numero: "text-amber-700", fondo: "bg-amber-50" },
  violet: { anillo: "ring-violet-500", numero: "text-violet-700", fondo: "bg-violet-50" },
};

const URGENCIA = {
  alta: "bg-red-100 text-red-800",
  media: "bg-amber-100 text-amber-800",
  baja: "bg-slate-100 text-slate-600",
};

// Bandeja "Hoy": lo que hay que hacer con los pedidos, arriba del Resumen.
export default function BandejaHoy() {
  const [datos, setDatos] = useState(null);
  const [grupo, setGrupo] = useState("");
  const [aviso, setAviso] = useState(null);
  const [estadoArca, setEstadoArca] = useState(null);
  const [cargando, setCargando] = useState(true);

  const cargar = useCallback(async () => {
    if (!esAdminLocal()) return;
    setCargando(true);
    const r = await pedidoAdmin("/admin/hoy");
    setCargando(false);
    if (!r.ok) {
      setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo cargar la bandeja de hoy.") });
      return;
    }
    setDatos(r.datos);
    setGrupo((actual) => actual || grupoInicial(r.datos?.grupos));
  }, []);

  useEffect(() => {
    const id = window.setTimeout(cargar, 0);
    let vigente = true;
    leerEstadoArca().then((estado) => { if (vigente) setEstadoArca(estado); });
    return () => { vigente = false; window.clearTimeout(id); };
  }, [cargar]);

  const alTerminar = (resultado) => {
    setAviso(resultado);
    if (resultado?.recargar) cargar();
  };

  const grupos = datos?.grupos || {};
  const elegido = GRUPOS_HOY.find((g) => g.id === grupo) || GRUPOS_HOY[0];
  const bloque = grupos[elegido.id] || { total: 0, pedidos: [] };
  const mayoristas = Number(datos?.mayoristas_por_aprobar || 0);
  const vencidas = datos?.cuentas_vencidas || [];
  const totalVencidas = Number(datos?.cuentas_vencidas_total || 0);

  return (
    <section aria-labelledby="titulo-hoy" className="mb-8">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="titulo-hoy" className="text-xl font-bold text-slate-900">Hoy</h2>
          <p className="text-sm text-slate-500">Lo que falta hacer con los pedidos. Tocá un recuadro para ver la lista.</p>
        </div>
        <button type="button" onClick={cargar} disabled={cargando} className="btn btn-fantasma btn-sm">
          {cargando ? "Actualizando…" : "Actualizar"}
        </button>
      </div>

      {mayoristas > 0 && (
        <Link href="/admin/clientes#por-aprobar" className="mb-3 flex items-center justify-between gap-3 rounded-lg border border-sky-300 bg-sky-50 px-4 py-3 text-sm text-sky-900 hover:bg-sky-100">
          <span><strong>{mayoristas}</strong> {mayoristas === 1 ? "taller o comercio pide" : "talleres o comercios piden"} precios mayoristas.</span>
          <span className="whitespace-nowrap font-semibold">Revisar →</span>
        </Link>
      )}

      {totalVencidas > 0 && (
        <div className="mb-3 rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-900">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span><strong>{totalVencidas}</strong> {totalVencidas === 1 ? "cuenta corriente vencida" : "cuentas corrientes vencidas"} · {pesosAr(datos.cuentas_vencidas_monto)}</span>
            <Link href="/admin/cuentas-corrientes" className="whitespace-nowrap font-semibold hover:underline">Cuentas corrientes →</Link>
          </div>
          <ul className="mt-2 space-y-1">
            {vencidas.slice(0, 5).map((c) => (
              <li key={c.email} className="flex flex-wrap items-center justify-between gap-2">
                <Link href={rutaCuentaCliente(c.email)} className="font-medium hover:underline">{c.empresa || c.nombre || c.email}</Link>
                <span>vencido <strong>{pesosAr(c.vencido)}</strong> · saldo {pesosAr(c.saldo)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {GRUPOS_HOY.map((g) => {
          const b = grupos[g.id] || { total: 0, monto: 0 };
          const color = COLORES[g.color];
          const activo = g.id === elegido.id;
          return (
            <button
              key={g.id}
              type="button"
              aria-pressed={activo}
              onClick={() => setGrupo(g.id)}
              className={`rounded-xl border border-slate-200 p-4 text-left shadow-sm transition hover:shadow ${activo ? `ring-2 ${color.anillo} ${color.fondo}` : "bg-white"}`}
            >
              <span className={`block text-3xl font-bold ${Number(b.total) ? color.numero : "text-slate-400"}`}>{datos ? b.total : "…"}</span>
              <span className="mt-1 block text-sm font-semibold text-slate-900">{g.titulo}</span>
              <span className="block text-xs text-slate-500">{g.ayuda}</span>
              {(g.id === "por_cobrar" || g.id === "para_preparar") && Number(b.monto) > 0 && (
                <span className="mt-1 block text-xs font-medium text-slate-700">{pesosAr(b.monto)}</span>
              )}
            </button>
          );
        })}
      </div>

      <AvisoAdmin aviso={aviso} />

      <div className="mt-4 rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
          <h3 className="font-semibold text-slate-900">{elegido.titulo}</h3>
          {bloque.total > (bloque.pedidos || []).length && (
            <Link href="/admin/pedidos" className="text-sm font-semibold text-[#243f8c] hover:underline">
              Ver los {bloque.total} en Pedidos →
            </Link>
          )}
        </div>
        {!datos ? (
          <p className="px-4 py-4 text-sm text-slate-500">{cargando ? "Cargando…" : "Sin datos."}</p>
        ) : !(bloque.pedidos || []).length ? (
          <p className="px-4 py-4 text-sm text-slate-500">No hay pedidos acá. Todo al día.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {bloque.pedidos.map((p) => (
              <FilaHoy key={`${elegido.id}-${p._id}`} pedido={p} grupo={elegido.id} estadoArca={estadoArca} alTerminar={alTerminar} />
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function FilaHoy({ pedido, grupo, estadoArca, alTerminar }) {
  const nombre = pedido.cliente_nombre || pedido.cliente_email || "Sin nombre";
  const whatsapp = whatsappCliente(pedido.cliente_telefono, mensajeWhatsAppPedido(pedido, pedido.cliente_nombre));
  const antiguedad = textoAntiguedad(pedido.horas);
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <Link href={rutaFichaPedido(pedido._id)} className="font-mono font-semibold text-[#243f8c] hover:underline">#{idCorto(pedido._id)}</Link>
          <span className="font-semibold text-slate-900">{nombre}</span>
          {pedido.cliente_empresa && <span className="text-slate-500">· {pedido.cliente_empresa}</span>}
          <span className={`rounded-full px-2 py-0.5 text-xs ${pedido.cliente_tipo === "B2B" ? "bg-sky-100 text-sky-800" : "bg-slate-100 text-slate-600"}`}>{tipoCliente(pedido.cliente_tipo)}</span>
          {pedido.revisar && <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-700">Revisar</span>}
        </p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-slate-600">
          <span className="font-semibold text-slate-900">{pesosAr(pedido.total)}</span>
          {antiguedad && (
            <span className={`rounded px-1.5 py-0.5 ${grupo === "por_cobrar" ? URGENCIA[urgenciaCobro(pedido.horas)] : ""}`}>{antiguedad}</span>
          )}
          <span>· {textoPago(pedido.estado_pago)}</span>
          <span>· {textoEntrega(pedido)}</span>
          {whatsapp && (
            <a href={whatsapp} target="_blank" rel="noopener noreferrer" className="font-semibold text-emerald-700 hover:underline">· WhatsApp</a>
          )}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <AccionesPedido pedido={pedido} estadoArca={estadoArca} alTerminar={alTerminar} />
        <Link href={rutaFichaPedido(pedido._id)} className="rounded border border-slate-400 px-2 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50">Ver ficha</Link>
      </div>
    </li>
  );
}
