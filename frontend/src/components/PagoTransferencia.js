"use client";

import { useEffect, useState } from "react";
import { API_URL, authFetch } from "../lib/api";
import { textoError, validarComprobante } from "../lib/etapa4.mjs";

// Datos bancarios del pedido por transferencia y subida del comprobante (Etapa 4).
export default function PagoTransferencia({ pedidoId }) {
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [archivo, setArchivo] = useState(null);
  const [subiendo, setSubiendo] = useState(false);
  const [recarga, setRecarga] = useState(0);

  useEffect(() => {
    if (!pedidoId) return undefined;
    let activa = true;
    authFetch(`${API_URL}/pagos/transferencia/${encodeURIComponent(pedidoId)}`)
      .then(async (respuesta) => {
        const cuerpo = await respuesta.json().catch(() => ({}));
        if (!activa) return;
        if (!respuesta.ok) {
          // 404 = backend sin Etapa 4 todavía; 409 = no es por transferencia.
          if (respuesta.status !== 404 && respuesta.status !== 409) setError(textoError(cuerpo.detail));
          setDatos(null);
          return;
        }
        setDatos(cuerpo);
      })
      .catch(() => activa && setError("No se pudieron cargar los datos de transferencia."));
    return () => {
      activa = false;
    };
  }, [pedidoId, recarga]);

  async function subir(evento) {
    evento.preventDefault();
    const problema = validarComprobante(archivo);
    if (problema) {
      setError(problema);
      return;
    }
    setSubiendo(true);
    setError("");
    setMensaje("");
    try {
      const formulario = new FormData();
      formulario.append("archivo", archivo);
      const respuesta = await authFetch(`${API_URL}/pagos/comprobante/${encodeURIComponent(pedidoId)}`, {
        method: "POST",
        body: formulario,
      });
      const cuerpo = await respuesta.json().catch(() => ({}));
      if (!respuesta.ok) throw new Error(textoError(cuerpo.detail, "No se pudo subir el comprobante."));
      setMensaje(cuerpo.mensaje || "Comprobante recibido.");
      setArchivo(null);
      setRecarga((n) => n + 1);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubiendo(false);
    }
  }

  if (!datos) {
    return error ? <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p> : null;
  }

  const banco = datos.datos || {};
  const pagado = datos.estado_pago === "APROBADO";
  const comprobante = datos.comprobante;

  return (
    <section className="mt-6 rounded-xl border border-slate-200 bg-slate-50 p-5 text-left">
      <h2 className="text-lg font-bold">Pagá por transferencia</h2>
      {banco.instrucciones && <p className="mt-1 text-sm text-slate-600">{banco.instrucciones}</p>}
      <dl className="mt-3 grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
        <dt className="text-slate-500">Total a transferir</dt>
        <dd className="font-semibold">${Number(datos.total || 0).toLocaleString("es-AR")}</dd>
        {banco.alias && (<><dt className="text-slate-500">Alias</dt><dd className="font-mono font-semibold">{banco.alias}</dd></>)}
        {banco.cbu && (<><dt className="text-slate-500">CBU/CVU</dt><dd className="font-mono">{banco.cbu}</dd></>)}
        {banco.titular && (<><dt className="text-slate-500">Titular</dt><dd>{banco.titular}</dd></>)}
        {banco.cuit && (<><dt className="text-slate-500">CUIT</dt><dd>{banco.cuit}</dd></>)}
        {banco.banco && (<><dt className="text-slate-500">Banco</dt><dd>{banco.banco}</dd></>)}
      </dl>

      {pagado ? (
        <p className="mt-4 rounded-lg bg-green-100 p-3 text-sm text-green-800">Pago confirmado. ¡Gracias!</p>
      ) : (
        <form onSubmit={subir} className="mt-4 space-y-2">
          {comprobante && (
            <p className="text-sm text-slate-600">
              Comprobante {comprobante.estado === "RECHAZADO" ? "rechazado" : "recibido"}: {comprobante.nombre}
              {comprobante.estado === "RECHAZADO" && comprobante.motivo ? ` (${comprobante.motivo})` : ""}.
              {comprobante.estado !== "RECHAZADO" && " Lo estamos revisando."}
            </p>
          )}
          <label className="block text-sm font-medium text-slate-700">
            {comprobante ? "Subir otro comprobante" : "Subí el comprobante (PDF o imagen, hasta 5 MB)"}
            <input
              type="file"
              accept="application/pdf,image/jpeg,image/png,image/webp"
              onChange={(e) => setArchivo(e.target.files?.[0] || null)}
              className="mt-1 block w-full text-sm"
            />
          </label>
          <button type="submit" disabled={subiendo || !archivo} className="rounded-lg bg-[#28499a] px-4 py-2 text-sm font-semibold text-white disabled:bg-gray-400">
            {subiendo ? "Subiendo..." : "Enviar comprobante"}
          </button>
        </form>
      )}
      {mensaje && <p className="mt-3 rounded-lg bg-green-100 p-3 text-sm text-green-800">{mensaje}</p>}
      {error && <p role="alert" className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    </section>
  );
}
