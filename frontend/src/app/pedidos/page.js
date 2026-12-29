
"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { API_URL, authFetch, getCurrentUser } from "../../lib/api";
import MiCuentaCorriente from "../../components/MiCuentaCorriente";

function suscribirCambiosDeSesion(callback) {
  if (typeof window === "undefined") return () => {};
  window.addEventListener("storage", callback);
  return () => window.removeEventListener("storage", callback);
}

function obtenerSesion() {
  const usuario = getCurrentUser();
  return usuario ? JSON.stringify(usuario) : null;
}

async function obtenerPedidos(email, signal) {
  const respuesta = await authFetch(
    `${API_URL}/pedidos/cliente/${encodeURIComponent(email)}`,
    { signal }
  );
  const datos = await respuesta.json();

  if (!respuesta.ok) {
    throw new Error(datos.detail || "No se pudieron obtener los pedidos.");
  }

  return datos;
}


export default function PedidosPage() {
  const [pedidos, setPedidos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const sesion = useSyncExternalStore(
    suscribirCambiosDeSesion,
    obtenerSesion,
    () => null
  );
  const usuario = sesion ? JSON.parse(sesion) : null;
  const clienteEmail = usuario?.email || "";

  // ==========================================
  // CARGAR PEDIDOS
  // ==========================================

  useEffect(() => {
    if (!clienteEmail) return undefined;

    const controller = new AbortController();
    let activa = true;

    obtenerPedidos(clienteEmail, controller.signal)
      .then((datos) => {
        if (!activa) return;
        setPedidos(datos);
        setError("");
      })
      .catch((err) => {
        if (!activa) return;
        console.error("Error cargando pedidos:", err);
        setError(err.message || "No se pudieron cargar los pedidos.");
      })
      .finally(() => {
        if (activa) setCargando(false);
      });

    return () => {
      activa = false;
      controller.abort();
    };
  }, [clienteEmail]);

  async function cargarPedidos(email = clienteEmail) {
    try {
      setCargando(true);
      setError("");
      if (!email) throw new Error("Iniciá sesión para ver tus pedidos.");
      const datos = await obtenerPedidos(email);
      setPedidos(datos);
    } catch (err) {
      console.error("Error cargando pedidos:", err);

      setError(err.message || "No se pudieron cargar los pedidos.");
    } finally {
      setCargando(false);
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
        dateStyle: "medium",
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
      case "RECHAZADO":
        return "bg-red-100 text-red-800";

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
      case "CANCELADO":
        return "bg-red-100 text-red-800";

      default:
        return "bg-gray-100 text-gray-800";
    }
  }

  // ==========================================
  // CARGANDO
  // ==========================================

  if (!clienteEmail) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-6xl rounded-xl bg-white p-8 text-center shadow-sm">
          <h1 className="text-3xl font-bold">Iniciá sesión para ver tus pedidos</h1>
          <Link href="/login" className="mt-5 inline-block rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white">
            Iniciar sesión
          </Link>
        </div>
      </main>
    );
  }

  if (cargando) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-6xl">
          <p className="text-gray-600">Cargando pedidos…</p>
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
        <div className="mx-auto max-w-6xl">
          <h1 className="text-3xl font-bold">Mis pedidos</h1>

          <div className="mt-6 rounded-xl bg-red-100 p-5 text-red-800">
            {error}
          </div>

          <button
            onClick={cargarPedidos}
            className="mt-5 rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white"
          >
            Reintentar
          </button>
        </div>
      </main>
    );
  }

  // ==========================================
  // PANTALLA
  // ==========================================

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="mx-auto max-w-6xl">

        {/* ====================================
            ENCABEZADO
        ==================================== */}

        <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-bold uppercase tracking-widest text-gray-500">
              R.A.P.E.L · Tandil
            </p>

            <h1 className="mt-2 text-3xl font-bold text-gray-900">
              Mis pedidos
            </h1>

            <p className="mt-2 text-gray-600">
              Historial de compras de {clienteEmail}
            </p>
          </div>

          <div className="flex gap-3">
            <Link
              href="/productos"
              className="rounded-lg border bg-white px-5 py-2 font-semibold hover:bg-gray-100"
            >
              ← Productos
            </Link>

            <Link
              href="/carrito"
              className="rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white hover:bg-[#1f3a7d]"
            >
              Mi carrito
            </Link>
          </div>
        </div>

        <MiCuentaCorriente />

        {/* ====================================
            SIN PEDIDOS
        ==================================== */}

        {pedidos.length === 0 ? (
          <div className="rounded-xl bg-white p-10 text-center shadow-sm">
            <h2 className="text-2xl font-semibold">
              Todavía no tenés pedidos
            </h2>

            <p className="mt-3 text-gray-600">
              Cuando realices una compra, aparecerá acá.
            </p>

            <Link
              href="/productos"
              className="mt-6 inline-block rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white"
            >
              Ver productos
            </Link>
          </div>
        ) : (

          /* =================================
             LISTADO
          ================================= */

          <div className="space-y-6">
            {pedidos.map((pedido) => (
              <article
                key={pedido._id}
                className="rounded-xl bg-white p-6 shadow-sm"
              >

                {/* ==========================
                    CABECERA PEDIDO
                ========================== */}

                <div className="flex flex-col gap-4 border-b pb-5 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <p className="text-sm text-gray-500">
                      Número de pedido
                    </p>

                    <p className="mt-1 break-all font-mono text-sm font-semibold">
                      {pedido._id}
                    </p>

                    <p className="mt-2 text-sm text-gray-500">
                      Fecha: {formatearFecha(pedido.fecha)}
                    </p>
                  </div>

                  <div className="flex flex-col gap-2 sm:items-end">
                    <span
                      className={`inline-block rounded-full px-3 py-1 text-sm font-semibold ${obtenerClaseEstado(
                        pedido.estado
                      )}`}
                    >
                      Pedido: {pedido.estado}
                    </span>

                    <span
                      className={`inline-block rounded-full px-3 py-1 text-sm font-semibold ${obtenerClasePago(
                        pedido.estado_pago
                      )}`}
                    >
                      Pago: {pedido.estado_pago === "CUENTA_CORRIENTE" ? "a cuenta corriente" : pedido.estado_pago}
                    </span>
                  </div>
                </div>

                {/* ==========================
                    PRODUCTOS
                ========================== */}

                <div className="mt-5">
                  <h2 className="text-lg font-bold">Productos</h2>

                  <div className="mt-4 space-y-3">
                    {(pedido.items || []).map((item, indice) => (
                      <div
                        key={`${item.codigo}-${indice}`}
                        className="rounded-lg border p-4"
                      >
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                          <div>
                            <p className="font-semibold">
                              {item.nombre}
                            </p>

                            <p className="mt-1 text-sm text-gray-500">
                              Código: {item.codigo}
                            </p>

                            <p className="text-sm text-gray-500">
                              SKU: {item.sku}
                            </p>
                          </div>

                          <div className="sm:text-right">
                            <p className="text-sm text-gray-500">
                              {item.cantidad} unidad(es)
                            </p>

                            <p className="font-semibold">
                              ${formatearPrecio(item.subtotal)}
                            </p>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* ==========================
                    RESUMEN
                ========================== */}

                <div className="mt-6 border-t pt-5">
                  <div className="grid gap-4 sm:grid-cols-4">
                    <div>
                      <p className="text-sm text-gray-500">Subtotal</p>

                      <p className="font-semibold">
                        ${formatearPrecio(pedido.subtotal)}
                      </p>
                    </div>

                    <div>
                      <p className="text-sm text-gray-500">Descuento</p>

                      <p className="font-semibold">
                        ${formatearPrecio(pedido.descuento)}
                      </p>
                    </div>

                    <div>
                      <p className="text-sm text-gray-500">IVA</p>

                      <p className="font-semibold">
                        ${formatearPrecio(pedido.iva)}
                      </p>
                    </div>

                    <div>
                      <p className="text-sm text-gray-500">Total</p>

                      <p className="text-xl font-bold">
                        ${formatearPrecio(pedido.total)}
                      </p>
                    </div>
                  </div>
                </div>

                {/* ==========================
                    MEDIO DE PAGO
                ========================== */}

                <div className="mt-5 rounded-lg bg-gray-50 p-4">
                  <p className="text-sm text-gray-500">
                    Medio de pago
                  </p>

                  <p className="mt-1 font-semibold">
                    {pedido.medio_pago || "No especificado"}
                  </p>

                  {pedido.cupon && (
                    <p className="mt-2 text-sm text-gray-600">
                      Cupón utilizado:{" "}
                      <span className="font-semibold">
                        {pedido.cupon}
                      </span>
                    </p>
                  )}
                </div>

                {/* ==========================
                    VER DETALLE DEL PEDIDO
                ========================== */}

                <div className="mt-5 border-t pt-5">
                  <Link
                    href={`/pedidos/${pedido._id}`}
                    className="inline-block rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white transition hover:bg-[#1f3a7d]"
                  >
                    Ver detalle del pedido →
                  </Link>
                </div>

              </article>
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
