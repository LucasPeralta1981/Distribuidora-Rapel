"use client";
import { useEffect, useState } from "react";
import { API_URL, authFetch } from "../lib/api";
import { pesos, textoSaldo, textoVencimiento } from "../lib/cuentaCorriente.mjs";

const ZONA = "America/Argentina/Buenos_Aires";
const fecha = (iso) => (iso ? new Date(iso).toLocaleDateString("es-AR", { timeZone: ZONA }) : "—");

// "Mi cuenta corriente": sólo aparece si el cliente tiene cuenta (el servidor
// responde con los datos del dueño del token, nunca de otro cliente).
export default function MiCuentaCorriente() {
  const [cuenta, setCuenta] = useState(null);
  const [abierto, setAbierto] = useState(false);
  const [error, setError] = useState("");
  const [bajando, setBajando] = useState(false);

  useEffect(() => {
    let vigente = true;
    authFetch(`${API_URL}/cuenta-corriente/mia`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((datos) => { if (vigente && datos?.tiene_cuenta) setCuenta(datos); })
      .catch(() => {});
    return () => { vigente = false; };
  }, []);

  async function descargar() {
    setBajando(true);
    setError("");
    try {
      const r = await authFetch(`${API_URL}/cuenta-corriente/mia/pdf`, { cache: "no-store" });
      if (!r.ok) throw new Error("No se pudo descargar el estado de cuenta.");
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = "estado-de-cuenta-rapel.pdf";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(e.message);
    } finally {
      setBajando(false);
    }
  }

  if (!cuenta) return null;
  const pendientes = cuenta.pedidos_pendientes || [];
  const movimientos = [...(cuenta.movimientos || [])].reverse();

  return (
    <section aria-labelledby="titulo-cta-cte" className="mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id="titulo-cta-cte" className="text-lg font-bold text-slate-900">Mi cuenta corriente</h2>
          <p className="text-sm text-slate-500">
            {cuenta.habilitada ? `Plazo de pago: ${cuenta.plazo_dias} días.` : "Por ahora no podés sumar compras a cuenta. Escribinos si necesitás reactivarla."}
          </p>
        </div>
        <button type="button" onClick={descargar} disabled={bajando} className="rounded-lg border border-[#243f8c] px-3 py-1.5 text-sm font-semibold text-[#243f8c] hover:bg-blue-50 disabled:opacity-60">
          {bajando ? "Descargando…" : "Descargar estado de cuenta"}
        </button>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
      <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div><dt className="text-xs text-slate-500">Saldo</dt><dd className="font-bold">{textoSaldo(cuenta.saldo)}</dd></div>
        <div><dt className="text-xs text-slate-500">Disponible</dt><dd className="font-bold">{pesos(cuenta.disponible)}</dd></div>
        <div><dt className="text-xs text-slate-500">Límite</dt><dd className="font-bold">{pesos(cuenta.limite_credito)}</dd></div>
        <div><dt className="text-xs text-slate-500">Vencido</dt><dd className={`font-bold ${Number(cuenta.vencido) > 0 ? "text-red-700" : ""}`}>{pesos(cuenta.vencido)}</dd></div>
      </dl>
      {pendientes.length > 0 && (
        <div className="mt-3">
          <h3 className="text-sm font-semibold text-slate-800">Próximos vencimientos</h3>
          <ul className="mt-1 divide-y divide-slate-100 text-sm">
            {pendientes.map((p) => (
              <li key={p.pedido_id} className="flex flex-wrap justify-between gap-2 py-1.5">
                <span>Pedido #{String(p.pedido_id).slice(-8).toUpperCase()} · {fecha(p.fecha)}</span>
                <span><strong>{pesos(p.pendiente)}</strong> · <span className={p.vencido ? "text-red-700" : "text-slate-600"}>{textoVencimiento(p)} ({fecha(p.vencimiento)})</span></span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <button type="button" onClick={() => setAbierto(!abierto)} className="mt-3 text-sm font-semibold text-[#243f8c] hover:underline" aria-expanded={abierto}>
        {abierto ? "Ocultar movimientos" : `Ver movimientos (${movimientos.length})`}
      </button>
      {abierto && (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[480px] text-sm">
            <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-1.5">Fecha</th><th>Concepto</th><th className="text-right">Debe</th><th className="text-right">Haber</th><th className="text-right">Saldo</th></tr></thead>
            <tbody>
              {movimientos.map((m) => (
                <tr key={m._id} className="border-b border-slate-100">
                  <td className="py-1.5">{fecha(m.fecha)}</td>
                  <td>{m.detalle || m.tipo_texto}</td>
                  <td className="text-right">{m.debe ? pesos(m.debe) : ""}</td>
                  <td className="text-right text-emerald-700">{m.haber ? pesos(m.haber) : ""}</td>
                  <td className="text-right font-medium">{pesos(m.saldo)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
