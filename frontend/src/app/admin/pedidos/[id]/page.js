"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { pedidoAdmin } from "../../../../lib/admin";
import { rutaFacturaPedido } from "../../../../lib/etapa1.mjs";
import { rutaPedirAProveedor } from "../../../../lib/pedidoProveedor.mjs";
import { colorEstadoPedido, cuerpoDevolucion, esPagoDevuelto, puedeDevolver, textoEstadoPedido } from "../../../../lib/pedidosAdmin.mjs";
import { facturaEmitida, fechaArca } from "../../../../lib/facturaArca.mjs";
import {
  esRetiro,
  idCorto,
  mensajeWhatsAppPedido,
  pesosAr,
  textoEntrega,
  textoMedioPago,
  textoPago,
  tipoCliente,
  whatsappCliente,
} from "../../../../lib/bandejaHoy.mjs";
import { AvisoAdmin, errorAdmin, useCargaAdmin } from "../../../../components/PanelAdmin";
import { AvisoArca, leerEstadoArca } from "../../../../components/FacturaArca";
import AccionesPedido from "../../../../components/AccionesPedido";
import { pesos as pesosCc, rutaCuentaCliente, textoVencimientoFecha } from "../../../../lib/cuentaCorriente.mjs";

const ZONA = "America/Argentina/Buenos_Aires";

function fechaHora(iso) {
  if (!iso) return "—";
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return String(iso);
  return fecha.toLocaleString("es-AR", { timeZone: ZONA, day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

function Caja({ titulo, children, accion }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-base font-bold text-slate-900">{titulo}</h2>
        {accion}
      </div>
      {children}
    </section>
  );
}

function Dato({ etiqueta, children }) {
  if (children === null || children === undefined || children === "") return null;
  return (
    <div className="flex gap-2 py-0.5 text-sm">
      <dt className="w-32 shrink-0 text-slate-500">{etiqueta}</dt>
      <dd className="min-w-0 break-words text-slate-900">{children}</dd>
    </div>
  );
}

export default function FichaPedidoAdmin() {
  const { id } = useParams();
  const pedidoId = String(id || "");
  const [ficha, setFicha] = useState(null);
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState(null);
  const [estadoArca, setEstadoArca] = useState(null);
  const [nota, setNota] = useState("");
  const [guardandoNota, setGuardandoNota] = useState(false);

  const cargar = useCallback(async () => {
    const r = await pedidoAdmin(`/admin/pedido/${encodeURIComponent(pedidoId)}`);
    if (r.ok) {
      setFicha(r.datos);
      setError("");
    } else {
      setError(errorAdmin(r, "No se pudo abrir el pedido."));
    }
  }, [pedidoId]);
  useCargaAdmin(cargar);

  useEffect(() => {
    let vigente = true;
    leerEstadoArca().then((estado) => { if (vigente) setEstadoArca(estado); });
    return () => { vigente = false; };
  }, []);

  const alTerminar = (resultado) => {
    setAviso(resultado);
    if (resultado?.recargar) cargar();
  };

  async function guardarNota(evento) {
    evento.preventDefault();
    if (!nota.trim()) return;
    setGuardandoNota(true);
    const r = await pedidoAdmin(`/admin/pedido/${encodeURIComponent(pedidoId)}/nota`, { method: "POST", body: JSON.stringify({ texto: nota.trim() }) });
    setGuardandoNota(false);
    if (r.ok) {
      setNota("");
      setFicha((actual) => ({ ...actual, notas_internas: r.datos.notas_internas || [] }));
    } else {
      setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo guardar la nota.") });
    }
  }

  async function cancelar() {
    if (!window.confirm("¿Cancelar este pedido? Se devuelve el stock y no se puede deshacer.")) return;
    const r = await pedidoAdmin(`/admin/pedido/${encodeURIComponent(pedidoId)}/cancelar`, { method: "PUT" });
    alTerminar(r.ok ? { tipo: "ok", texto: "Pedido cancelado.", recargar: true } : { tipo: "error", texto: errorAdmin(r, "No se pudo cancelar.") });
  }

  async function devolver() {
    const pedido = ficha.pedido;
    const motivo = window.prompt(`Devolución del pedido #${idCorto(pedido._id)}.\nMotivo (obligatorio, queda en Auditoría):`);
    if (motivo === null) return;
    const armado = cuerpoDevolucion(motivo, true);
    if (armado.error) { setAviso({ tipo: "error", texto: armado.error }); return; }
    const reponer = window.confirm("¿Vuelven los productos al stock?\n\nAceptar: sí, se reponen.\nCancelar: no se reponen (por ejemplo, producto dañado).");
    if (!window.confirm(`¿Confirmás la devolución por ${pesosAr(pedido.total)}?\n\nEl pedido queda cancelado y el pago como devuelto. Stock: ${reponer ? "se repone" : "NO se repone"}.\nEsto no devuelve la plata: hacelo vos por Mercado Pago, el banco o en efectivo.`)) return;
    const r = await pedidoAdmin(`/admin/pedido/${encodeURIComponent(pedido._id)}/devolver`, { method: "PUT", body: JSON.stringify(cuerpoDevolucion(motivo, reponer).cuerpo) });
    if (!r.ok) { setAviso({ tipo: "error", texto: errorAdmin(r, "No se pudo registrar la devolución.") }); return; }
    alTerminar({ tipo: "ok", texto: ["Devolución registrada.", ...(r.datos.avisos || [])].join(" "), recargar: true });
  }

  if (error) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-10">
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-800">{error}</p>
        <Link href="/admin/pedidos" className="mt-4 inline-block font-semibold text-[#243f8c] hover:underline">← Volver a Pedidos</Link>
      </main>
    );
  }
  if (!ficha) return <main className="mx-auto max-w-6xl px-4 py-10 text-slate-500">Cargando pedido…</main>;

  const { pedido, cliente, pagos = [], factura_interna: facturaInterna, historial = [], notas_internas: notas = [] } = ficha;
  const estado = String(pedido.estado || "PENDIENTE").toUpperCase();
  const cancelado = estado === "CANCELADO";
  const nombreCliente = cliente?.nombre || pedido.nombre_facturacion || pedido.cliente_email;
  const telefono = cliente?.telefono || pedido.telefono || "";
  const whatsapp = whatsappCliente(telefono, mensajeWhatsAppPedido(pedido, cliente?.nombre));
  const items = Array.isArray(pedido.items) ? pedido.items : [];
  const pedidoParaAcciones = { ...pedido, _id: pedido._id };

  return (
    <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
      <div className="mb-3 flex flex-wrap gap-3 text-sm">
        <Link href="/admin/dashboard" className="font-semibold text-[#243f8c] hover:underline">← Hoy</Link>
        <Link href="/admin/pedidos" className="font-semibold text-[#243f8c] hover:underline">Pedidos</Link>
      </div>

      <header className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Pedido <span className="font-mono">#{idCorto(pedido._id)}</span></h1>
            <p className="mt-1 text-sm text-slate-500">{fechaHora(pedido.fecha)} · {nombreCliente}</p>
            <p className="mt-2 flex flex-wrap gap-1.5">
              <span className={`inline-flex rounded-full border px-2 text-xs font-semibold leading-5 ${colorEstadoPedido(estado)}`}>{textoEstadoPedido(estado)}</span>
              {estado !== "PAGADO" && <span className={`inline-flex rounded-full border px-2 text-xs font-semibold leading-5 ${String(pedido.estado_pago).toUpperCase() === "APROBADO" ? "border-emerald-300 bg-emerald-50 text-emerald-800" : esPagoDevuelto(pedido) ? "border-red-300 bg-red-50 text-red-700" : "border-amber-300 bg-amber-50 text-amber-800"}`}>{textoPago(pedido.estado_pago)}</span>}
              <span className="inline-flex rounded-full border border-slate-300 bg-slate-50 px-2 text-xs font-semibold leading-5 text-slate-700">{esRetiro(pedido) ? "Retiro" : "Envío"}</span>
              {facturaEmitida(pedido) && <span className="inline-flex rounded-full border border-emerald-300 bg-emerald-50 px-2 text-xs font-semibold leading-5 text-emerald-800">Facturado ARCA</span>}
              {pedido.revision?.estado === "PENDIENTE" && <Link href="/admin/pagos" className="inline-flex rounded-full border border-red-300 bg-red-50 px-2 text-xs font-semibold leading-5 text-red-700">Revisar pago</Link>}
            </p>
          </div>
          <p className="text-right"><span className="block text-xs text-slate-500">Total</span><span className="text-2xl font-bold text-slate-900">{pesosAr(pedido.total)}</span></p>
        </div>
        <div className="mt-4 border-t border-slate-100 pt-4">
          <AccionesPedido pedido={pedidoParaAcciones} estadoArca={estadoArca} alTerminar={alTerminar} grande />
          <div className="mt-3 flex flex-wrap gap-2 text-sm">
            <Link href={`/admin/presupuestos?pedido=${encodeURIComponent(pedido._id)}`} className="rounded border border-slate-300 px-2 py-1 font-medium text-slate-700 hover:bg-slate-50">Nota de pedido</Link>
            {!cancelado && <Link href={rutaFacturaPedido(pedido._id)} className="rounded border border-slate-300 px-2 py-1 font-medium text-slate-700 hover:bg-slate-50">Comprobante interno</Link>}
            {!cancelado && <Link href={rutaPedirAProveedor(pedido._id)} className="rounded border border-slate-300 px-2 py-1 font-medium text-slate-700 hover:bg-slate-50">Pedir a proveedor</Link>}
            {!cancelado && <Link href={`/admin/seriales?pedido=${encodeURIComponent(pedido._id)}`} className="rounded border border-slate-300 px-2 py-1 font-medium text-slate-700 hover:bg-slate-50">Seriales</Link>}
            {puedeDevolver(pedido) && <button type="button" onClick={devolver} className="rounded border border-red-600 px-2 py-1 font-medium text-red-700 hover:bg-red-50">Devolver</button>}
            {!cancelado && String(pedido.estado_pago).toUpperCase() !== "APROBADO" && <button type="button" onClick={cancelar} className="rounded border border-red-600 px-2 py-1 font-medium text-red-700 hover:bg-red-50">Cancelar pedido</button>}
          </div>
        </div>
      </header>

      <AvisoAdmin aviso={aviso} />
      <div className="mt-4"><AvisoArca estado={estadoArca} /></div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-4">
          <Caja titulo={`Productos (${items.length})`}>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-sm">
                <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-1.5">Código</th><th>Producto</th><th className="text-right">Cant.</th><th className="text-right">Precio</th><th className="text-right">Subtotal</th></tr></thead>
                <tbody>
                  {items.map((item, i) => (
                    <tr key={`${item.codigo}-${i}`} className="border-b border-slate-100">
                      <td className="py-1.5 font-mono text-xs">{item.codigo}</td>
                      <td>{item.nombre}{item.combo?.nombre ? <span className="block text-xs text-slate-500">Combo: {item.combo.nombre}</span> : null}{item.descuento_especial ? <span className="block text-xs text-emerald-700">Descuento {pesosAr(item.descuento_especial)}</span> : null}</td>
                      <td className="text-right">{item.cantidad}</td>
                      <td className="text-right">{pesosAr(item.precio_unitario ?? item.precio)}</td>
                      <td className="text-right font-medium">{pesosAr(item.subtotal)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <dl className="mt-3 ml-auto max-w-xs text-sm">
              <div className="flex justify-between py-0.5"><dt className="text-slate-500">Subtotal</dt><dd>{pesosAr(pedido.subtotal)}</dd></div>
              {Number(pedido.descuento) > 0 && <div className="flex justify-between py-0.5"><dt className="text-slate-500">Descuentos{pedido.cupon ? ` (cupón ${pedido.cupon})` : ""}</dt><dd>−{pesosAr(pedido.descuento)}</dd></div>}
              {Number(pedido.costo_envio) > 0 && <div className="flex justify-between py-0.5"><dt className="text-slate-500">Envío</dt><dd>{pesosAr(pedido.costo_envio)}</dd></div>}
              <div className="flex justify-between border-t border-slate-200 py-1 font-bold"><dt>Total</dt><dd>{pesosAr(pedido.total)}</dd></div>
              {pedido.iva_incluido && <div className="flex justify-between text-xs text-slate-500"><dt>IVA incluido</dt><dd>{pesosAr(pedido.iva)}</dd></div>}
            </dl>
          </Caja>

          <Caja titulo="Pagos">
            <dl>
              <Dato etiqueta="Estado">{textoPago(pedido.estado_pago)}</Dato>
              <Dato etiqueta="Medio">{textoMedioPago(pedido.medio_pago)}{pedido.medio_pago_elegido ? ` (eligió ${textoMedioPago(pedido.medio_pago_elegido)})` : ""}</Dato>
              <Dato etiqueta="Fecha de pago">{pedido.fecha_pago ? fechaHora(pedido.fecha_pago) : ""}</Dato>
              <Dato etiqueta="Detalle">{pedido.nota_pago}</Dato>
              <Dato etiqueta="Registró">{pedido.pago_registrado_por}</Dato>
              {pedido.cta_cte && <Dato etiqueta="Cuenta corriente">{`Pendiente ${pesosCc(pedido.cta_cte.pendiente)} · vence ${fechaHora(pedido.cta_cte.vencimiento).slice(0, 10)}${Number(pedido.cta_cte.pendiente) > 0 ? ` (${textoVencimientoFecha(pedido.cta_cte.vencimiento)})` : ""}`}</Dato>}
              {pedido.medio_cobro && <Dato etiqueta="Cobrado con">{textoMedioPago(pedido.medio_cobro)}</Dato>}
              <Dato etiqueta="Comprobante">{pedido.comprobante ? `Transferencia · ${String(pedido.comprobante.estado || "").toLowerCase() || "cargado"}` : ""}</Dato>
            </dl>
            {pagos.length > 0 && (
              <ul className="mt-3 divide-y divide-slate-100 rounded-lg border border-slate-100 text-sm">
                {pagos.map((pago, i) => (
                  <li key={pago._id || i} className="flex flex-wrap justify-between gap-2 px-3 py-2">
                    <span>{textoMedioPago(pago.medio_pago)} · {fechaHora(pago.fecha)}{pago.referencia ? ` · ref. ${pago.referencia}` : ""}{pago.devuelto ? " · devuelto" : ""}</span>
                    <span className="font-semibold">{pesosAr(pago.monto)}</span>
                  </li>
                ))}
              </ul>
            )}
            {pedido.devolucion && (
              <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">Devuelto el {fechaHora(pedido.devolucion.fecha)}: {pedido.devolucion.motivo} {pedido.devolucion.stock_devuelto ? "(stock repuesto)" : "(sin reponer stock)"}.</p>
            )}
          </Caja>

          <Caja titulo="Factura">
            <dl>
              {facturaEmitida(pedido) ? (
                <>
                  <Dato etiqueta="ARCA">Factura {pedido.arca.letra} {pedido.arca.numero_fiscal}</Dato>
                  <Dato etiqueta="CAE">{pedido.arca.cae} · vence {fechaArca(pedido.arca.cae_vencimiento)}</Dato>
                  {pedido.arca.ambiente === "HOMOLOGACION" && <Dato etiqueta="Ambiente">Homologación (prueba, sin valor fiscal)</Dato>}
                </>
              ) : (
                <Dato etiqueta="ARCA">{String(pedido.estado_pago).toUpperCase() === "APROBADO" ? "Sin emitir: usá el botón Factura ARCA de arriba." : "Se emite cuando el pedido esté pagado."}</Dato>
              )}
              <Dato etiqueta="Comprobante interno">{facturaInterna?.numero ? `N° ${facturaInterna.numero}` : "—"}</Dato>
              <Dato etiqueta="A nombre de">{pedido.nombre_facturacion}</Dato>
              <Dato etiqueta="DNI / CUIT">{pedido.dni_cuit}</Dato>
              <Dato etiqueta="Domicilio">{pedido.direccion_facturacion}</Dato>
            </dl>
          </Caja>
        </div>

        <div className="space-y-4">
          <Caja titulo="Cliente">
            {cliente ? (
              <dl>
                <Dato etiqueta="Nombre">{cliente.nombre || "—"}</Dato>
                <Dato etiqueta="Tipo"><span className={`rounded-full px-2 py-0.5 text-xs ${cliente.tipo === "B2B" ? "bg-sky-100 text-sky-800" : "bg-slate-100 text-slate-700"}`}>{tipoCliente(cliente.tipo)}</span></Dato>
                <Dato etiqueta="Empresa">{cliente.empresa}</Dato>
                <Dato etiqueta="CUIT">{cliente.cuit}</Dato>
                <Dato etiqueta="Email"><a href={`mailto:${cliente.email}`} className="text-[#243f8c] hover:underline">{cliente.email}</a></Dato>
                <Dato etiqueta="Teléfono">{telefono}</Dato>
                <Dato etiqueta="Pedidos">{cliente.pedidos}</Dato>
                <Dato etiqueta="Estado">{cliente.estado_cliente && cliente.estado_cliente !== "ACTIVO" ? cliente.estado_cliente.charAt(0) + cliente.estado_cliente.slice(1).toLowerCase() : ""}</Dato>
              </dl>
            ) : (
              <p className="text-sm text-slate-600">{pedido.cliente_email || "Sin cliente"} (no tiene cuenta registrada)</p>
            )}
            <div className="mt-3 flex flex-wrap gap-2">
              {whatsapp ? (
                <a href={whatsapp} target="_blank" rel="noopener noreferrer" className="rounded-lg bg-emerald-600 px-3 py-2 text-sm font-semibold text-white hover:bg-emerald-700">Escribir por WhatsApp</a>
              ) : (
                <span className="text-xs text-slate-500">Sin teléfono para WhatsApp.</span>
              )}
              {pedido.cliente_email && <Link href={rutaCuentaCliente(pedido.cliente_email)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">Cuenta corriente</Link>}
            </div>
          </Caja>

          <Caja titulo="Entrega">
            <dl>
              <Dato etiqueta="Modalidad">{textoEntrega(pedido)}</Dato>
              <Dato etiqueta="Costo de envío">{Number(pedido.costo_envio) > 0 ? pesosAr(pedido.costo_envio) : ""}</Dato>
            </dl>
          </Caja>

          <Caja titulo="Historial">
            {historial.length ? (
              <ol className="relative ml-2 border-l border-slate-200">
                {historial.map((evento, i) => (
                  <li key={`${evento.fecha}-${i}`} className="mb-3 ml-4">
                    <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-white bg-[#243f8c]" aria-hidden="true" />
                    <p className="text-sm font-medium text-slate-900">{evento.texto}</p>
                    <p className="text-xs text-slate-500">{fechaHora(evento.fecha)}{evento.por ? ` · ${evento.por}` : ""}</p>
                    {evento.motivo && <p className="text-xs text-slate-600">{evento.motivo}</p>}
                  </li>
                ))}
              </ol>
            ) : <p className="text-sm text-slate-500">Sin movimientos.</p>}
          </Caja>

          <Caja titulo="Notas internas">
            <p className="-mt-2 mb-2 text-xs text-slate-500">Sólo las ves vos: el cliente no las ve.</p>
            {notas.length > 0 && (
              <ul className="mb-3 space-y-2">
                {notas.map((n, i) => (
                  <li key={`${n.fecha}-${i}`} className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-slate-800">
                    <p className="whitespace-pre-wrap">{n.texto}</p>
                    <p className="mt-0.5 text-xs text-slate-500">{fechaHora(n.fecha)}{n.por ? ` · ${n.por}` : ""}</p>
                  </li>
                ))}
              </ul>
            )}
            <form onSubmit={guardarNota} className="space-y-2">
              <label htmlFor="nota-interna" className="sr-only">Nueva nota interna</label>
              <textarea id="nota-interna" rows={2} maxLength={1000} value={nota} onChange={(e) => setNota(e.target.value)} placeholder="Ej.: lo retira el hermano el viernes" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              <button type="submit" disabled={guardandoNota || !nota.trim()} className="rounded-lg bg-[#243f8c] px-3 py-2 text-sm font-semibold text-white disabled:bg-slate-400">{guardandoNota ? "Guardando…" : "Agregar nota"}</button>
            </form>
          </Caja>
        </div>
      </div>
    </main>
  );
}
