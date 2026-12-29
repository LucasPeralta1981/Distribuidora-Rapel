"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { API_URL, authFetch } from "../../../lib/api";
import { nombreMedio } from "../../../lib/etapa4.mjs";
import PagoTransferencia from "../../../components/PagoTransferencia";
import { separarItemsPedido } from "../../../lib/combos.mjs";
import { fechaArca } from "../../../lib/facturaArca.mjs";

async function obtenerPedido(pedidoId, signal) {
  const respuesta = await authFetch(
    `${API_URL}/pedidos/${encodeURIComponent(pedidoId)}`,
    { signal }
  );
  const datos = await respuesta.json();

  if (!respuesta.ok) {
    throw new Error(datos.detail || "No se pudo obtener el pedido.");
  }

  return datos;
}

async function obtenerFactura(pedidoId, signal) {
  const respuesta = await authFetch(
    `${API_URL}/facturas/pedido/${encodeURIComponent(pedidoId)}`,
    { signal }
  );

  if (respuesta.status === 404) return null;

  const datos = await respuesta.json();
  if (!respuesta.ok) {
    throw new Error(datos.detail || "No se pudo obtener la factura.");
  }

  return datos;
}


export default function PedidoDetallePage() {
  const params = useParams();

  const pedido_id = params?.pedido_id;

  const [pedido, setPedido] = useState(null);

  const [factura, setFactura] = useState(null);

  const [cargando, setCargando] = useState(true);

  const [cargandoFactura, setCargandoFactura] = useState(true);

  const [error, setError] = useState("");
  const [errorFactura, setErrorFactura] = useState("");
  const [descargandoFactura, setDescargandoFactura] = useState(false);
  const [pagando, setPagando] = useState(false);
  const [errorPago, setErrorPago] = useState("");

  // QA 29/12: un pedido con Mercado Pago que quedó sin pagar no tenía forma
  // de retomar el pago. Se pide un link nuevo (POST /pagos/crear-link).
  async function pagarConMercadoPago() {
    try {
      setPagando(true);
      setErrorPago("");
      const respuesta = await authFetch(
        `${API_URL}/pagos/crear-link/${encodeURIComponent(pedido_id)}`,
        { method: "POST" }
      );
      const datos = await respuesta.json().catch(() => ({}));
      if (!respuesta.ok || !datos.checkout_url) {
        const detalle = typeof datos.detail === "string" ? datos.detail : datos.detail?.mensaje;
        throw new Error(detalle || "No se pudo iniciar el pago. Probá de nuevo en unos minutos.");
      }
      window.location.href = datos.checkout_url;
    } catch (err) {
      setErrorPago(err.message);
      setPagando(false);
    }
  }

  // ==========================================
  // CARGAR PEDIDO
  // ==========================================

  useEffect(() => {
    if (!pedido_id) {
      return undefined;
    }

    const controller = new AbortController();
    let activa = true;

    obtenerPedido(pedido_id, controller.signal)
      .then((datos) => {
        if (!activa) return;
        setPedido(datos);
        setError("");
      })
      .catch((err) => {
        if (!activa) return;
        console.error("Error cargando pedido:", err);
        setError(err.message || "No se pudo cargar el pedido.");
      })
      .finally(() => {
        if (activa) setCargando(false);
      });

    obtenerFactura(pedido_id, controller.signal)
      .then((datos) => {
        if (!activa) return;
        setFactura(datos);
        setErrorFactura("");
      })
      .catch((err) => {
        if (!activa) return;
        console.error("Error cargando factura:", err);
        setFactura(null);
        setErrorFactura(err.message || "No se pudo consultar la factura.");
      })
      .finally(() => {
        if (activa) setCargandoFactura(false);
      });

    return () => {
      activa = false;
      controller.abort();
    };
  }, [pedido_id]);

  async function cargarPedido() {
    try {
      setCargando(true);
      setError("");
      const datos = await obtenerPedido(pedido_id);
      setPedido(datos);
    } catch (err) {
      console.error("Error cargando pedido:", err);

      setError(
        err.message || "No se pudo cargar el pedido."
      );
    } finally {
      setCargando(false);
    }
  }

  // ==========================================
  // CARGAR FACTURA
  // ==========================================

  async function cargarFactura() {
    try {
      setCargandoFactura(true);
      setErrorFactura("");
      const datos = await obtenerFactura(pedido_id);
      setFactura(datos);
    } catch (err) {
      console.error("Error cargando factura:", err);
      setFactura(null);
      setErrorFactura(err.message || "No se pudo consultar la factura.");
    } finally {
      setCargandoFactura(false);
    }
  }

  async function descargarFacturaPdf() {
    try {
      setDescargandoFactura(true);
      setErrorFactura("");

      const respuesta = await authFetch(
        API_URL + "/facturas/pdf/" + encodeURIComponent(pedido_id)
      );

      if (!respuesta.ok) {
        const datos = await respuesta.json().catch(() => ({}));
        throw new Error(datos.detail || "No se pudo descargar la factura.");
      }

      const archivo = await respuesta.blob();
      const url = URL.createObjectURL(archivo);
      const enlace = document.createElement("a");
      enlace.href = url;
      enlace.download = "factura-" + pedido_id + ".pdf";
      document.body.appendChild(enlace);
      enlace.click();
      enlace.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setErrorFactura(err.message || "No se pudo descargar la factura.");
    } finally {
      setDescargandoFactura(false);
    }
  }

  // ==========================================
  // FORMATEAR FECHA
  // ==========================================

  function formatearFecha(fecha) {
    if (!fecha) {
      return "-";
    }

    try {
      return new Date(fecha).toLocaleString("es-AR", {
        dateStyle: "long",
        timeStyle: "short",
      });
    } catch {
      return fecha;
    }
  }

  // ==========================================
  // FORMATEAR DINERO
  // ==========================================

  function formatearPrecio(valor) {
    return Number(valor || 0).toLocaleString("es-AR", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }

  // ==========================================
  // ESTADO DEL PEDIDO
  // ==========================================

  function obtenerClaseEstado(estado) {
    switch (estado) {
      case "PENDIENTE":
        return "bg-yellow-100 text-yellow-800";

      case "PREPARANDO":
        return "bg-blue-100 text-blue-800";

      case "DESPACHADO":
        return "bg-purple-100 text-purple-800";

      case "ENTREGADO":
        return "bg-green-100 text-green-800";

      case "CANCELADO":
        return "bg-red-100 text-red-800";

      case "RECHAZADO":
        return "bg-red-100 text-red-800";

      case "PAGADO":
        return "bg-green-100 text-green-800";

      default:
        return "bg-gray-100 text-gray-800";
    }
  }

  // ==========================================
  // ESTADO DEL PAGO
  // ==========================================

  function obtenerClasePago(estado) {
    switch (estado) {
      case "APROBADO":
        return "bg-green-100 text-green-800";

      case "PENDIENTE":
        return "bg-yellow-100 text-yellow-800";

      case "RECHAZADO":
        return "bg-red-100 text-red-800";

      case "CANCELADO":
        return "bg-red-100 text-red-800";

      case "DEVUELTO":
        return "bg-purple-100 text-purple-800";

      default:
        return "bg-gray-100 text-gray-800";
    }
  }

  // ==========================================
  // CARGANDO
  // ==========================================

  if (cargando) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-5xl">
          <p className="text-gray-600">
            Cargando pedido...
          </p>
        </div>
      </main>
    );
  }

  // ==========================================
  // ERROR
  // ==========================================

  if (error) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-5xl">
          <Link
            href="/pedidos"
            className="inline-block rounded-lg border bg-white px-5 py-2 hover:bg-gray-100"
          >
            ← Volver a mis pedidos
          </Link>

          <div className="mt-6 rounded-xl bg-red-100 p-5 text-red-800">
            {error}
          </div>

          <button
            onClick={cargarPedido}
            className="mt-5 rounded-lg text-sm bg-[#28499a] px-5 py-2 font-semibold text-white"
          >
            Reintentar
          </button>
        </div>
      </main>
    );
  }

  // ==========================================
  // SI NO HAY PEDIDO
  // ==========================================

  if (!pedido) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-5xl">
          <p className="text-gray-600">
            No se encontró el pedido.
          </p>

          <Link
            href="/pedidos"
            className="mt-5 inline-block rounded-lg text-sm bg-[#28499a] px-5 py-2 font-semibold text-white"
          >
            Volver a mis pedidos
          </Link>
        </div>
      </main>
    );
  }

  // ==========================================
  // PANTALLA
  // ==========================================

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="mx-auto max-w-5xl">

        {/* =====================================
            NAVEGACIÓN
        ===================================== */}

        <div className="mb-6">
          <Link
            href="/pedidos"
            className="inline-block rounded-lg border bg-white px-5 py-2 font-semibold hover:bg-gray-100"
          >
            ← Volver a mis pedidos
          </Link>
        </div>

        {/* =====================================
            ENCABEZADO
        ===================================== */}

        <div className="rounded-xl bg-white p-6 shadow-sm">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">

            <div>
              <p className="text-sm font-bold uppercase tracking-widest text-gray-500">
                R.A.P.E.L · Tandil
              </p>

              <h1 className="mt-2 text-3xl font-bold text-gray-900">
                Detalle del pedido
              </h1>

              <p className="mt-3 text-sm text-gray-500">
                Número de pedido
              </p>

              <p className="mt-1 break-all font-mono text-sm font-semibold">
                {pedido._id}
              </p>
            </div>

            {/* ESTADOS */}

            <div className="flex flex-col gap-2 sm:items-end">

              <span
                className={
                  `rounded-full px-4 py-2 text-sm font-semibold ` +
                  obtenerClaseEstado(pedido.estado)
                }
              >
                Pedido: {pedido.estado}
              </span>

              <span
                className={
                  `rounded-full px-4 py-2 text-sm font-semibold ` +
                  obtenerClasePago(pedido.estado_pago)
                }
              >
                Pago: {pedido.estado_pago}
              </span>

            </div>
          </div>

          <div className="mt-5 border-t pt-5">
            <p className="text-sm text-gray-500">
              Fecha del pedido
            </p>

            <p className="mt-1 font-semibold">
              {formatearFecha(pedido.fecha)}
            </p>
          </div>
        </div>

        {/* =====================================
            CLIENTE
        ===================================== */}

        <div className="mt-6 rounded-xl bg-white p-6 shadow-sm">

          <h2 className="text-xl font-bold">
            Datos del cliente
          </h2>

          <div className="mt-4">
            <p className="text-sm text-gray-500">
              Email
            </p>

            <p className="mt-1 font-semibold">
              {pedido.cliente_email}
            </p>
          </div>

        </div>

        {/* =====================================
            PRODUCTOS
        ===================================== */}

        <div className="mt-6 rounded-xl bg-white p-6 shadow-sm">

          <h2 className="text-xl font-bold">
            Productos
          </h2>

          <div className="mt-5 space-y-4">

            {separarItemsPedido(pedido).combos.map((combo, indice) => (
              <div key={`combo-${indice}`} className="rounded-xl border border-[#28499a]/30 bg-blue-50/40 p-5">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0">
                    <p className="text-xs font-semibold uppercase tracking-wide text-[#28499a]">
                      Oferta del día{combo.oferta_titulo ? ` · ${combo.oferta_titulo}` : ""}
                    </p>
                    <h3 className="mt-1 text-lg font-bold">{combo.nombre}</h3>
                    <ul className="mt-2 space-y-0.5 text-sm text-gray-600">
                      {(combo.items || []).map((componente) => (
                        <li key={componente.codigo}>
                          {componente.cantidad * (combo.cantidad || 1)} x {componente.nombre}{" "}
                          <span className="text-xs text-gray-400">(código {componente.codigo})</span>
                        </li>
                      ))}
                    </ul>
                    <p className="mt-2 text-sm text-gray-600">Precio del combo: ${formatearPrecio(combo.precio)}</p>
                  </div>
                  <div className="sm:text-right">
                    <p className="text-sm text-gray-500">Cantidad</p>
                    <p className="text-lg font-semibold">{combo.cantidad}</p>
                    <p className="mt-2 text-sm text-gray-500">Subtotal</p>
                    <p className="text-xl font-bold">${formatearPrecio(combo.subtotal)}</p>
                  </div>
                </div>
              </div>
            ))}

            {separarItemsPedido(pedido).sueltos.map(
              (item, indice) => (

                <div
                  key={
                    item.codigo +
                    "-" +
                    indice
                  }
                  className="rounded-xl border p-5"
                >

                  <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">

                    <div>

                      <h3 className="text-lg font-bold">
                        {item.nombre}
                      </h3>

                      <p className="mt-2 text-sm text-gray-500">
                        Código: {item.codigo}
                      </p>

                      <p className="text-sm text-gray-500">
                        SKU: {item.sku}
                      </p>

                      <p className="mt-2 text-sm text-gray-600">
                        Precio unitario: $
                        {formatearPrecio(item.precio)}
                      </p>

                    </div>

                    <div className="sm:text-right">

                      <p className="text-sm text-gray-500">
                        Cantidad
                      </p>

                      <p className="text-lg font-semibold">
                        {item.cantidad}
                      </p>

                      <p className="mt-2 text-sm text-gray-500">
                        Subtotal
                      </p>

                      <p className="text-xl font-bold">
                        $
                        {formatearPrecio(
                          item.subtotal
                        )}
                      </p>

                    </div>

                  </div>

                </div>
              )
            )}

          </div>

        </div>

        {/* =====================================
            RESUMEN ECONÓMICO
        ===================================== */}

        <div className="mt-6 rounded-xl bg-white p-6 shadow-sm">

          <h2 className="text-xl font-bold">
            Resumen de compra
          </h2>

          <div className="mt-5 space-y-4">

            <div className="flex justify-between">
              <span className="text-gray-600">
                Subtotal
              </span>

              <span className="font-semibold">
                $
                {formatearPrecio(
                  pedido.subtotal
                )}
              </span>
            </div>

            <div className="flex justify-between">
              <span className="text-gray-600">
                Descuento
              </span>

              <span className="font-semibold">
                $
                {formatearPrecio(
                  pedido.descuento
                )}
              </span>
            </div>

            {pedido.cupon && (
              <div className="flex justify-between">
                <span className="text-gray-600">
                  Cupón
                </span>

                <span className="font-semibold">
                  {pedido.cupon}
                </span>
              </div>
            )}

            <div className="flex justify-between">
              <span className="text-gray-600">
                {pedido.iva_incluido ? "IVA incluido (21%)" : "IVA"}
              </span>

              <span className="font-semibold">
                $
                {formatearPrecio(
                  pedido.iva
                )}
              </span>
            </div>

            <div className="border-t pt-4">

              <div className="flex justify-between">

                <span className="text-xl font-bold">
                  Total
                </span>

                <span className="text-2xl font-bold">
                  $
                  {formatearPrecio(
                    pedido.total
                  )}
                </span>

              </div>

            </div>

          </div>

        </div>

        {/* =====================================
            PAGO
        ===================================== */}

        <div className="mt-6 rounded-xl bg-white p-6 shadow-sm">

          <h2 className="text-xl font-bold">
            Información de pago
          </h2>

          <div className="mt-5 grid gap-5 sm:grid-cols-2">

            <div>
              <p className="text-sm text-gray-500">
                Medio de pago
              </p>

              <p className="mt-1 font-semibold">
                {pedido.medio_pago
                  ? nombreMedio(pedido.medio_pago)
                  : "No especificado"}
              </p>
            </div>

            <div>
              <p className="text-sm text-gray-500">
                Estado del pago
              </p>

              <p className="mt-1 font-semibold">
                {pedido.estado_pago ||
                  "No especificado"}
              </p>
            </div>

          </div>

          {/* PREFERENCE ID */}

          {pedido.medio_pago === "MERCADOPAGO" &&
            ["PENDIENTE", "RECHAZADO"].includes(pedido.estado_pago) &&
            !["CANCELADO", "RECHAZADO"].includes(pedido.estado) && (
            <div className="mt-5 rounded-lg border border-yellow-200 bg-yellow-50 p-4">
              <p className="text-sm text-yellow-900">
                Este pedido todavía no está pagado.
              </p>
              <button
                type="button"
                onClick={pagarConMercadoPago}
                disabled={pagando}
                className="mt-3 rounded-lg bg-[#009ee3] px-5 py-2 text-sm font-semibold text-white hover:bg-[#0089c7] disabled:opacity-60"
              >
                {pagando ? "Abriendo Mercado Pago…" : "Pagar con Mercado Pago"}
              </button>
              {errorPago && (
                <p role="alert" className="mt-2 text-sm text-red-700">{errorPago}</p>
              )}
            </div>
          )}

          {pedido.preference_id && (
            <div className="mt-5">

              <p className="text-sm text-gray-500">
                Referencia de Mercado Pago
              </p>

              <p className="mt-1 break-all font-mono text-xs">
                {pedido.preference_id}
              </p>

            </div>
          )}

          {pedido.medio_pago === "TRANSFERENCIA" && pedido.estado !== "CANCELADO" && (
            <PagoTransferencia pedidoId={pedido._id} />
          )}

        </div>

        {/* =====================================
            FACTURA
        ===================================== */}

        <div className="mt-6 rounded-xl bg-white p-6 shadow-sm">

          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">

            <div>
              <h2 className="text-xl font-bold">
                Factura
              </h2>

              <p className="mt-1 text-sm text-gray-500">
                Comprobante asociado a este pedido
              </p>
            </div>

          </div>

          {/* CARGANDO FACTURA */}

          {cargandoFactura && (
            <div className="mt-5 rounded-lg bg-gray-50 p-4">
              <p className="text-sm text-gray-600">
                Consultando factura...
              </p>
            </div>
          )}

          {/* FACTURA DISPONIBLE */}

          {!cargandoFactura && factura && (
            <div className="mt-5 rounded-xl border p-5">

              <div className="grid gap-5 sm:grid-cols-2">

                <div>
                  <p className="text-sm text-gray-500">
                    {factura.cae ? "Factura electrónica" : "Número de factura"}
                  </p>

                  <p className="mt-1 text-lg font-bold">
                    {factura.cae ? `Factura ${factura.letra} ${factura.numero_fiscal}` : `#${factura.numero}`}
                  </p>
                  {factura.cae && (
                    <p className="mt-1 text-xs text-gray-600">
                      CAE {factura.cae} · vence {fechaArca(factura.cae_vencimiento)}
                    </p>
                  )}
                </div>

                <div>
                  <p className="text-sm text-gray-500">
                    Estado
                  </p>

                  <span className="mt-1 inline-block rounded-full bg-green-100 px-3 py-1 text-sm font-semibold text-green-800">
                    {factura.estado}
                  </span>
                </div>

                <div>
                  <p className="text-sm text-gray-500">
                    Fecha de emisión
                  </p>

                  <p className="mt-1 font-semibold">
                    {formatearFecha(factura.fecha)}
                  </p>
                </div>

                <div>
                  <p className="text-sm text-gray-500">
                    Total facturado
                  </p>

                  <p className="mt-1 text-lg font-bold">
                    $
                    {formatearPrecio(
                      factura.total
                    )}
                  </p>
                </div>

              </div>

              <div className="mt-5 border-t pt-5">

                {errorFactura && (
                  <p className="mb-3 text-sm text-red-700">{errorFactura}</p>
                )}

                <button
                  type="button"
                  onClick={descargarFacturaPdf}
                  disabled={descargandoFactura}
                  className="inline-block rounded-lg text-sm bg-[#28499a] px-5 py-2 font-semibold text-white transition hover:bg-[#1f3a7d] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {descargandoFactura ? "Preparando factura..." : "Descargar factura PDF"}
                </button>

              </div>

            </div>
          )}

          {/* FACTURA NO DISPONIBLE */}

          {!cargandoFactura && !factura && (
            <div className="mt-5 rounded-xl border border-yellow-200 bg-yellow-50 p-5">

              <p className="font-semibold text-yellow-800">
                Factura todavía no disponible
              </p>

              <p className="mt-2 text-sm text-yellow-700">
                La factura de este pedido todavía no
                está disponible. Esto puede ocurrir si
                el pago aún está pendiente o si la
                factura todavía no fue emitida.
              </p>

              {errorFactura && (
                <p role="alert" className="mt-3 text-sm text-red-700">
                  {errorFactura}
                </p>
              )}

              <button
                type="button"
                onClick={cargarFactura}
                disabled={cargandoFactura}
                className="mt-4 rounded-lg border border-yellow-400 bg-white px-4 py-2 text-sm font-semibold text-yellow-900 hover:bg-yellow-100 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {cargandoFactura ? "Consultando factura..." : "Volver a consultar"}
              </button>

            </div>
          )}

        </div>

        {/* =====================================
            ACCIONES
        ===================================== */}

        <div className="mt-6 flex flex-col gap-3 sm:flex-row">

          <Link
            href="/pedidos"
            className="rounded-lg border bg-white px-6 py-3 text-center font-semibold hover:bg-gray-100"
          >
            ← Mis pedidos
          </Link>

          <Link
            href="/productos"
            className="rounded-lg text-sm bg-[#28499a] px-5 py-2 text-center font-semibold text-white hover:bg-[#1f3a7d]"
          >
            Seguir comprando
          </Link>

        </div>

      </div>
    </main>
  );
}
