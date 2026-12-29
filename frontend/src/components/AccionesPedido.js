"use client";
import { useState } from "react";
import { pedidoAdmin } from "../lib/admin";
import { errorAdmin } from "./PanelAdmin";
import { BotonFacturaArca } from "./FacturaArca";
import {
  MEDIOS_COBRO,
  RUTA_ACCION,
  accionesPedido,
  detallePagoSugerido,
  etiquetaAccion,
  mensajeAccion,
} from "../lib/bandejaHoy.mjs";

const ESTILO = {
  cobrar: "border-emerald-600 bg-emerald-600 text-white hover:bg-emerald-700",
  preparar: "border-blue-600 text-blue-700 hover:bg-blue-50",
  despachar: "border-violet-600 text-violet-700 hover:bg-violet-50",
  entregar: "border-green-600 text-green-700 hover:bg-green-50",
};

// Acciones rápidas de un pedido (bandeja Hoy y ficha). Respeta las reglas del
// servidor: si un paso no corresponde, el servidor responde 409 y se muestra.
export default function AccionesPedido({ pedido, estadoArca, alTerminar, grande = false }) {
  const [enCurso, setEnCurso] = useState("");
  const [medio, setMedio] = useState("EFECTIVO");
  const acciones = accionesPedido(pedido);
  const tam = grande ? "px-3 py-2 text-sm" : "px-2 py-1 text-xs";

  async function ejecutar(accion) {
    let opciones = { method: "PUT" };
    if (accion === "cobrar") {
      const detalle = window.prompt(
        "Detalle del pago (queda en Auditoría). Podés dejar el texto sugerido o agregar la referencia:",
        detallePagoSugerido(medio)
      );
      if (detalle === null) return;
      if (detalle.trim().length < 5) {
        alTerminar?.({ tipo: "error", texto: "Escribí un detalle del pago de al menos 5 letras." });
        return;
      }
      opciones = { method: "PUT", body: JSON.stringify({ medio, nota: detalle.trim() }) };
    }
    setEnCurso(accion);
    const r = await pedidoAdmin(RUTA_ACCION[accion](pedido._id), opciones);
    setEnCurso("");
    if (!r.ok) {
      alTerminar?.({ tipo: "error", texto: errorAdmin(r, "No se pudo actualizar el pedido.") });
      return;
    }
    const extra = accion === "cobrar" && r.datos?.numero_factura ? ` Comprobante interno N° ${r.datos.numero_factura}.` : "";
    alTerminar?.({ tipo: "ok", texto: mensajeAccion(accion, pedido) + extra, recargar: true });
  }

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {acciones.map((accion) => accion === "cobrar" ? (
        <span key={accion} className="inline-flex items-center gap-1">
          <select
            aria-label="Medio de pago"
            value={medio}
            onChange={(e) => setMedio(e.target.value)}
            className={`rounded border border-emerald-600 bg-white ${grande ? "px-2 py-2 text-sm" : "px-1 py-1 text-xs"}`}
          >
            {MEDIOS_COBRO.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
          </select>
          <button type="button" disabled={Boolean(enCurso)} onClick={() => ejecutar(accion)} className={`rounded border font-semibold transition disabled:opacity-60 ${tam} ${ESTILO.cobrar}`}>
            {enCurso === accion ? "Guardando…" : etiquetaAccion(accion, pedido)}
          </button>
        </span>
      ) : (
        <button key={accion} type="button" disabled={Boolean(enCurso)} onClick={() => ejecutar(accion)} className={`rounded border font-semibold transition disabled:opacity-60 ${tam} ${ESTILO[accion]}`}>
          {enCurso === accion ? "Guardando…" : etiquetaAccion(accion, pedido)}
        </button>
      ))}
      <span className={grande ? "text-sm" : "text-xs"}>
      <BotonFacturaArca
        pedido={pedido}
        estado={estadoArca}
        alEmitir={(resultado) => {
          const f = resultado?.factura || {};
          alTerminar?.({ tipo: "ok", texto: resultado?.ya_emitida ? `Ya tenía la Factura ${f.letra} ${f.numero_fiscal}.` : `Factura ${f.letra} ${f.numero_fiscal} emitida · CAE ${f.cae}.`, recargar: true });
        }}
        alError={(texto) => alTerminar?.({ tipo: "error", texto })}
      />
      </span>
    </div>
  );
}
