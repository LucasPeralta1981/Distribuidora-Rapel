"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { API_URL, authFetch } from "../../../lib/api";

const ESTADOS_FINALES = ["APROBADO", "RECHAZADO"];

async function obtenerPedido(pedidoId, signal) {
  const respuesta = await authFetch(
    `${API_URL}/pedidos/${encodeURIComponent(pedidoId)}`,
    { cache: "no-store", signal }
  );
  const datos = await respuesta.json();

  if (!respuesta.ok) {
    throw new Error(datos.detail || "No se pudo consultar el pedido.");
  }

  return datos;
}

export default function ResultadoPagoPage() {
  return (
    <Suspense fallback={<main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6"><p>Consultando el estado del pago...</p></main>}>
      <ResultadoPagoContenido />
    </Suspense>
  );
}

function ResultadoPagoContenido() {
  const searchParams = useSearchParams();
  const pedidoId = searchParams.get("pedido_id");
  const [pedido, setPedido] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");

  const cargarPedido = useCallback(async ({ mostrarCarga = true } = {}) => {
    if (!pedidoId) return;
    if (mostrarCarga) setCargando(true);
    try {
      const datos = await obtenerPedido(pedidoId);
      setPedido(datos);
      setError("");
    } catch (err) {
      console.error(err);
      setError(err.message || "No se pudo consultar el estado del pago.");
    } finally {
      if (mostrarCarga) setCargando(false);
    }
  }, [pedidoId]);

  useEffect(() => {
    if (!pedidoId) return undefined;

    const controller = new AbortController();
    let activa = true;

    obtenerPedido(pedidoId, controller.signal)
      .then((datos) => {
        if (!activa) return;
        setPedido(datos);
        setError("");
      })
      .catch((err) => {
        if (!activa) return;
        console.error(err);
        setError(err.message || "No se pudo consultar el estado del pago.");
      })
      .finally(() => {
        if (activa) setCargando(false);
      });

    return () => {
      activa = false;
      controller.abort();
    };
  }, [pedidoId]);

  useEffect(() => {
    if (!pedido || ESTADOS_FINALES.includes(pedido.estado_pago)) {
      return undefined;
    }

    const intervalo = window.setInterval(
      () => cargarPedido({ mostrarCarga: false }),
      3000
    );
    return () => window.clearInterval(intervalo);
  }, [pedido, cargarPedido]);

  if (!pedidoId) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-3xl rounded-2xl bg-white p-8 shadow-sm">
          <h1 className="text-2xl font-bold">No encontramos el pedido</h1>
          <p className="mt-3 text-gray-600">El enlace de resultado no incluye el identificador del pedido.</p>
          <Link href="/pedidos" className="mt-6 inline-block rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white">
            Ver mis pedidos
          </Link>
        </div>
      </main>
    );
  }

  if (cargando) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-3xl">
          <p>Consultando el estado del pago...</p>
        </div>
      </main>
    );
  }

  if (error || !pedido) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-3xl rounded-2xl bg-white p-8 shadow-sm">
          <h1 className="text-2xl font-bold">
            No pudimos mostrar el resultado del pago
          </h1>
          <p className="mt-3 text-red-700">
            {error || "Pedido no encontrado."}
          </p>
          <button
            onClick={cargarPedido}
            className="mt-6 rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white hover:bg-[#1f3a7d]"
          >
            Reintentar
          </button>
        </div>
      </main>
    );
  }

  const estadoPago = pedido.estado_pago || "PENDIENTE";
  const aprobado = estadoPago === "APROBADO";
  const rechazado = estadoPago === "RECHAZADO";
  const titulo = aprobado
    ? "Pago aprobado"
    : rechazado
      ? "Pago rechazado"
      : "Pago pendiente";
  const descripcion = aprobado
    ? "Recibimos tu pago correctamente."
    : rechazado
      ? "El pago no pudo ser aprobado. Podés intentar nuevamente desde tus pedidos."
      : "Estamos esperando la confirmación de Mercado Pago. Esta pantalla se actualizará automáticamente.";
  const color = aprobado
    ? "bg-green-100 text-green-800"
    : rechazado
      ? "bg-red-100 text-red-800"
      : "bg-orange-100 text-orange-800";

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="mx-auto max-w-3xl">
        <div className="rounded-2xl bg-white p-8 shadow-sm">
          <div className={`rounded-lg p-5 ${color}`}>
            <h1 className="text-2xl font-bold">{titulo}</h1>
            <p className="mt-2">{descripcion}</p>
          </div>

          <div className="mt-6 space-y-5">
            <div>
              <p className="text-sm text-gray-500">Número de pedido</p>
              <p className="break-all font-mono font-semibold">
                {pedido._id || pedidoId}
              </p>
            </div>

            <div className="grid gap-5 sm:grid-cols-2">
              <div>
                <p className="text-sm text-gray-500">Estado del pago</p>
                <p className="font-semibold">{estadoPago}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500">Estado del pedido</p>
                <p className="font-semibold">{pedido.estado || "PENDIENTE"}</p>
              </div>
            </div>

            <div className="border-t pt-5">
              <p className="text-sm text-gray-500">Total</p>
              <p className="text-3xl font-bold">
                ${Number(pedido.total || 0).toLocaleString("es-AR")}
              </p>
            </div>
          </div>

          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <button
              onClick={cargarPedido}
              className="rounded-lg border px-5 py-3 text-center hover:bg-gray-100"
            >
              Actualizar estado
            </button>
            <Link
              href="/productos"
              className="rounded-lg text-sm bg-[#243f8c] px-5 py-2 text-center font-semibold text-white hover:bg-[#1f3a7d]"
            >
              Seguir comprando
            </Link>
          </div>
        </div>
      </div>
    </main>
  );
}
