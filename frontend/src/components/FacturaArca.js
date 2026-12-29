"use client";
import { useEffect, useState } from "react";
import { API_URL, authFetch } from "../lib/api";
import {
  CONDICIONES_RECEPTOR,
  DOC_TIPOS,
  MENSAJE_SIN_CONFIGURAR,
  facturaEmitida,
  fechaArca,
  letraFactura,
  pendienteDeVerificar,
  problemaReceptor,
  puedeFacturarArca,
  textoFacturaArca,
} from "../lib/facturaArca.mjs";

const pesos = (valor) => `$${Number(valor || 0).toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

async function pedirJson(ruta, opciones = {}) {
  const headers = new Headers(opciones.headers || {});
  if (opciones.body) headers.set("Content-Type", "application/json");
  const respuesta = await authFetch(`${API_URL}${ruta}`, { ...opciones, headers });
  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    const detalle = Array.isArray(datos.detail) ? datos.detail.map((d) => d.msg).filter(Boolean).join(" ") : datos.detail;
    const error = new Error(detalle || "No se pudo completar la operación.");
    error.status = respuesta.status;
    throw error;
  }
  return datos;
}

// Estado de la configuración de ARCA (null si el servidor todavía no tiene la función).
export async function leerEstadoArca() {
  try {
    return await pedirJson("/facturas/arca/estado");
  } catch (error) {
    if (error.status === 404) return null;
    return { configurado: false, mensaje: MENSAJE_SIN_CONFIGURAR, faltan: [], problemas: [error.message] };
  }
}

export async function descargarFacturaPdf(pedidoId) {
  const respuesta = await authFetch(`${API_URL}/facturas/pdf/${encodeURIComponent(pedidoId)}`);
  if (!respuesta.ok) {
    const datos = await respuesta.json().catch(() => ({}));
    throw new Error(datos.detail || "No se pudo descargar la factura.");
  }
  const archivo = await respuesta.blob();
  const url = URL.createObjectURL(archivo);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = `factura-${pedidoId}.pdf`;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Aviso arriba de la lista cuando falta configurar ARCA.
export function AvisoArca({ estado }) {
  if (!estado || estado.configurado) return null;
  const faltan = estado.faltan || [];
  const problemas = estado.problemas || [];
  return (
    <div role="status" className="mb-5 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
      <p className="font-semibold">{MENSAJE_SIN_CONFIGURAR}</p>
      <p className="mt-1">La factura electrónica con CAE está apagada hasta cargar el certificado en el servidor.</p>
      {faltan.length > 0 && <p className="mt-1">Faltan: {faltan.join(", ")}.</p>}
      {problemas.map((problema) => <p key={problema} className="mt-1">{problema}</p>)}
    </div>
  );
}

// Botón por pedido: emitir (pedido pagado), verificar (sin respuesta de ARCA) o ver la factura emitida.
export function BotonFacturaArca({ pedido, estado, alEmitir, alError }) {
  const [abierto, setAbierto] = useState(false);
  const [descargando, setDescargando] = useState(false);
  if (!estado) return null;

  if (facturaEmitida(pedido)) {
    const descargar = async () => {
      setDescargando(true);
      try { await descargarFacturaPdf(pedido._id); }
      catch (error) { alError?.(error.message); }
      finally { setDescargando(false); }
    };
    return (
      <button
        type="button"
        onClick={descargar}
        disabled={descargando}
        title={`CAE ${pedido.arca.cae} · vence ${fechaArca(pedido.arca.cae_vencimiento)}${pedido.arca.ambiente === "HOMOLOGACION" ? " · homologación (prueba)" : ""}`}
        className="inline-block font-medium border border-emerald-600 bg-emerald-50 px-2 py-1 rounded text-emerald-800 hover:bg-emerald-100 transition"
      >
        {descargando ? "Descargando…" : `${textoFacturaArca(pedido)} · PDF`}
      </button>
    );
  }

  if (!puedeFacturarArca(pedido)) return null;
  const verificar = pendienteDeVerificar(pedido);
  return (
    <>
      <button
        type="button"
        onClick={() => setAbierto(true)}
        disabled={!estado.configurado}
        title={estado.configurado ? "Emitir la factura electrónica de ARCA (con CAE)" : MENSAJE_SIN_CONFIGURAR}
        className={`inline-block font-medium border px-2 py-1 rounded transition ${verificar ? "border-red-500 text-red-700 hover:bg-red-50" : "border-emerald-600 text-emerald-700 hover:bg-emerald-50"} disabled:cursor-not-allowed disabled:border-slate-300 disabled:text-slate-400 disabled:hover:bg-transparent`}
      >
        {verificar ? "Verificar factura ARCA" : "Factura ARCA"}
      </button>
      {abierto && (
        <DialogoFacturaArca
          pedido={pedido}
          estado={estado}
          alCerrar={() => setAbierto(false)}
          alEmitir={(resultado) => { setAbierto(false); alEmitir?.(resultado); }}
        />
      )}
    </>
  );
}

function DialogoFacturaArca({ pedido, estado, alCerrar, alEmitir }) {
  const [previa, setPrevia] = useState(null);
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    let vigente = true;
    pedirJson(`/facturas/arca/pedido/${encodeURIComponent(pedido._id)}`)
      .then((respuesta) => {
        if (!vigente) return;
        setPrevia(respuesta);
        setDatos(respuesta.receptor);
        if (respuesta.ultimo_error) setError(respuesta.ultimo_error);
      })
      .catch((err) => { if (vigente) setError(err.message); });
    return () => { vigente = false; };
  }, [pedido._id]);

  useEffect(() => {
    const cerrarConEscape = (evento) => { if (evento.key === "Escape" && !enviando) alCerrar(); };
    window.addEventListener("keydown", cerrarConEscape);
    return () => window.removeEventListener("keydown", cerrarConEscape);
  }, [alCerrar, enviando]);

  const condicionEmisor = previa?.arca?.condicion_iva || estado.condicion_iva;
  const letra = datos ? letraFactura(condicionEmisor, datos.condicion_iva_receptor) : "";
  const problema = datos ? problemaReceptor(letra, datos) : "";
  const total = Number(pedido.total || 0);
  const neto = letra === "A" || letra === "B" ? Math.round((total / 1.21) * 100) / 100 : total;
  const cambiar = (campo, valor) => setDatos((actual) => ({ ...actual, [campo]: valor }));

  const emitir = async (evento) => {
    evento.preventDefault();
    if (problema) { setError(problema); return; }
    const ambiente = estado.produccion ? "PRODUCCIÓN (válida ante ARCA)" : "HOMOLOGACIÓN (prueba, sin validez fiscal)";
    if (!window.confirm(`¿Emitir Factura ${letra} por ${pesos(total)} en ${ambiente}? Una vez autorizada no se puede borrar: sólo anular con nota de crédito.`)) return;
    setEnviando(true);
    setError("");
    try {
      const resultado = await pedirJson(`/facturas/arca/emitir/${encodeURIComponent(pedido._id)}`, {
        method: "POST",
        body: JSON.stringify(datos),
      });
      alEmitir(resultado);
    } catch (err) {
      setError(err.message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-labelledby="titulo-factura-arca">
      <form onSubmit={emitir} className="max-h-[92vh] w-full max-w-lg overflow-y-auto whitespace-normal rounded-t-2xl bg-white p-5 text-left shadow-xl sm:rounded-2xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="titulo-factura-arca" className="text-lg font-bold text-[#173274]">Factura electrónica ARCA</h2>
            <p className="text-sm text-slate-600">Pedido #{String(pedido._id).slice(-8).toUpperCase()} · {pesos(total)}</p>
          </div>
          <button type="button" onClick={alCerrar} disabled={enviando} aria-label="Cerrar" className="text-slate-400 hover:text-slate-700">✕</button>
        </div>

        {!estado.produccion && (
          <p className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">Homologación: la factura es de prueba y no tiene validez fiscal. Para facturar de verdad, ARCA_PRODUCCION=true en el servidor.</p>
        )}
        {previa?.pendiente_verificar && (
          <p className="mt-3 rounded-lg bg-red-50 p-3 text-xs text-red-800">El intento anterior quedó sin respuesta de ARCA. Al emitir, primero se verifica si ya quedó autorizada, para no duplicarla.</p>
        )}

        {!datos && !error && <p className="mt-4 text-sm text-slate-500">Cargando datos del cliente…</p>}

        {datos && (
          <div className="mt-4 space-y-3">
            <label className="block text-sm font-medium text-slate-700">Condición frente al IVA del cliente
              <select value={datos.condicion_iva_receptor} onChange={(e) => cambiar("condicion_iva_receptor", e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2">
                {CONDICIONES_RECEPTOR.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
              </select>
            </label>
            <div className="grid gap-3 sm:grid-cols-[150px_1fr]">
              <label className="block text-sm font-medium text-slate-700">Documento
                <select value={datos.doc_tipo} onChange={(e) => cambiar("doc_tipo", e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2">
                  {DOC_TIPOS.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">Número
                <input value={datos.doc_tipo === "SIN_IDENTIFICAR" ? "" : datos.doc_nro} disabled={datos.doc_tipo === "SIN_IDENTIFICAR"} onChange={(e) => cambiar("doc_nro", e.target.value)} inputMode="numeric" maxLength={13} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 disabled:bg-slate-100" />
              </label>
            </div>
            <label className="block text-sm font-medium text-slate-700">Nombre o razón social
              <input value={datos.nombre} onChange={(e) => cambiar("nombre", e.target.value)} maxLength={200} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
            </label>
            <label className="block text-sm font-medium text-slate-700">Domicilio
              <input value={datos.domicilio} onChange={(e) => cambiar("domicilio", e.target.value)} maxLength={300} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
            </label>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <p className="font-semibold text-slate-900">Se emite: Factura {letra || "—"} · Punto de venta {estado.punto_venta}</p>
              {(letra === "A" || letra === "B") && <p className="text-slate-600">Neto {pesos(neto)} + IVA 21% {pesos(total - neto)} = {pesos(total)}</p>}
              {letra === "C" && <p className="text-slate-600">Total {pesos(total)} (sin IVA discriminado)</p>}
            </div>
          </div>
        )}

        {(error || problema) && <p role="alert" className="mt-3 rounded-lg bg-red-100 p-3 text-sm text-red-800">{error || problema}</p>}

        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <button type="button" onClick={alCerrar} disabled={enviando} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">Cancelar</button>
          <button type="submit" disabled={!datos || Boolean(problema) || enviando} className="rounded-lg bg-[#173274] px-4 py-2 text-sm font-semibold text-white disabled:bg-slate-400">
            {enviando ? "Emitiendo en ARCA…" : "Emitir factura"}
          </button>
        </div>
      </form>
    </div>
  );
}
