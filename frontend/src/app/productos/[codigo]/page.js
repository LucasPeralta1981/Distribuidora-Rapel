"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { API_URL, authFetch, getCurrentUser } from "../../../lib/api";
import ImagenProducto from "../../../lib/ImagenProducto";
import { enlaceWhatsApp, mensajeProducto } from "../../../lib/whatsapp";
import { disponible, etiquetaStock, maximoPedido, esAPedido } from "../../../lib/stock";


export default function ProductoDetalle() {
  const params = useParams();
  const codigo = params.codigo;

  const [producto, setProducto] = useState(null);
  const [cantidad, setCantidad] = useState("1");
  const [cargando, setCargando] = useState(true);
  const [agregando, setAgregando] = useState(false);
  const [mensaje, setMensaje] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!codigo) return undefined;

    const controlador = new AbortController();
    let activa = true;
    const usuario = getCurrentUser();
    const headers = usuario?.token ? { Authorization: `Bearer ${usuario.token}` } : undefined;

    fetch(`${API_URL}/productos/${encodeURIComponent(codigo)}`, {
      headers,
      signal: controlador.signal,
    })
      .then(async (respuesta) => {
        const datos = await respuesta.json().catch(() => ({}));
        if (!respuesta.ok) {
          throw new Error(datos.detail || "No se pudo obtener el producto.");
        }
        return datos;
      })
      .then((datos) => {
        if (!activa) return;
        setProducto(datos);
        setError("");
      })
      .catch((err) => {
        if (!activa || err.name === "AbortError") return;
        console.error("Error cargando producto:", err);
        setError(err.message || "No se pudo cargar el producto.");
      })
      .finally(() => {
        if (activa) setCargando(false);
      });

    return () => {
      activa = false;
      controlador.abort();
    };
  }, [codigo]);

  async function agregarAlCarrito() {
    if (!producto) return;

    const cantidadNumerica = Number(cantidad);
    if (
      !Number.isInteger(cantidadNumerica) ||
      cantidadNumerica < 1 ||
      cantidadNumerica > maximoPedido(producto)
    ) {
      setError(`Ingresá una cantidad entera entre 1 y ${maximoPedido(producto)}.`);
      return;
    }

    const usuario = getCurrentUser();
    if (!usuario) {
      setError("Iniciá sesión para agregar productos al carrito.");
      return;
    }

    try {
      setAgregando(true);
      setMensaje("");
      setError("");

      const respuesta = await authFetch(
        `${API_URL}/carrito/agregar`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            cliente_email: usuario.email,
            codigo_producto: producto.codigo,
            cantidad: cantidadNumerica,
          }),
        }
      );

      const datos = await respuesta.json();

      if (!respuesta.ok) {
        throw new Error(
          datos.detail || "No se pudo agregar el producto"
        );
      }

      setMensaje(datos.mensaje || "Producto agregado al carrito");

    } catch (err) {
      console.error(err);
      setError(err.message);
    } finally {
      setAgregando(false);
    }
  }

  const productoActual = producto && String(producto.codigo) === String(codigo)
    ? producto
    : null;
  const cantidadNumero = Number(cantidad);
  const cantidadValida = Number.isInteger(cantidadNumero)
    && cantidadNumero >= 1
    && cantidadNumero <= maximoPedido(productoActual);

  if (cargando || (producto && !productoActual)) {
    return (
      <main className="min-h-screen bg-[#eef3f8] p-8">
        <p>Cargando producto...</p>
      </main>
    );
  }

  if (error && !productoActual) {
    return (
      <main className="min-h-screen bg-[#eef3f8] p-8">
        <p className="text-red-600">{error}</p>

        <Link
          href="/productos"
          className="mt-4 inline-block"
        >
          ← Volver a productos
        </Link>
      </main>
    );
  }

  if (!productoActual) {
    return (
      <main className="min-h-screen bg-[#eef3f8] p-8">
        <p>Producto no encontrado.</p>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-[#eef3f8] px-4 py-8 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-6xl">

        <Link
          href="/productos"
          className="mb-6 inline-block rounded text-sm font-semibold text-gray-700 hover:text-black hover:underline"
        >
          ← Volver a productos
        </Link>

        <div className="grid gap-6 rounded-2xl border border-gray-200 bg-white p-4 shadow-sm sm:gap-8 sm:p-8 md:grid-cols-2">
          <div className="relative aspect-square overflow-hidden rounded-xl bg-gray-100">
            <ImagenProducto
              src={productoActual.imagen}
              alt={productoActual.nombre}
              sizes="(max-width: 768px) 100vw, 50vw"
              className="p-4 sm:p-8"
            />
          </div>

          <div className="flex flex-col">
            <p className="text-sm font-semibold uppercase tracking-wide text-gray-500">
              {productoActual.marca || "RAPEL"} · {productoActual.categoria || "Producto"}
            </p>

            <h1 className="mt-3 text-3xl font-bold leading-tight text-gray-900 sm:text-4xl">
              {productoActual.nombre}
            </h1>

            <p className="mt-3 text-sm text-gray-500">Código: {productoActual.codigo}</p>

            {productoActual.precio_tipo === "MAYORISTA" && (
              <p className="mt-6 text-sm font-semibold text-[#28499a]">Precio mayorista</p>
            )}
            <p className="mt-8 text-3xl font-bold text-gray-900">
              {productoActual.precio == null
                ? "Consultar precio"
                : "$" + Number(productoActual.precio).toLocaleString("es-AR")}
            </p>

            <p className={`mt-3 inline-flex w-fit items-center rounded-full px-3 py-1 text-sm font-semibold ${disponible(productoActual) ? (esAPedido(productoActual) ? "bg-sky-100 text-sky-800" : "bg-green-100 text-green-800") : "bg-red-100 text-red-800"}`}>
              {etiquetaStock(productoActual)}
            </p>

            <div className="mt-8 border-t pt-6">
              <h2 className="mb-2 text-lg font-semibold">Descripción</h2>
              <p className="whitespace-pre-line leading-7 text-gray-700">
                {productoActual.descripcion || "Consultanos para conocer más detalles de este producto."}
              </p>
            </div>

            {disponible(productoActual) && (
              <div className="mt-8">
                <label htmlFor="cantidad" className="mb-2 block font-semibold">
                  Cantidad
                </label>
                <div className="flex w-fit items-center rounded-lg border border-gray-300">
                  <button
                    type="button"
                    aria-label="Disminuir cantidad"
                    onClick={() => setCantidad(String(Math.max(1, (Number(cantidad) || 1) - 1)))}
                    disabled={cantidadNumero <= 1}
                    className="h-11 w-11 rounded-l-lg text-lg font-semibold hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    −
                  </button>
                  <input
                    id="cantidad"
                    type="number"
                    inputMode="numeric"
                    min="1"
                    max={maximoPedido(productoActual)}
                    step="1"
                    value={cantidad}
                    onChange={(event) => setCantidad(event.target.value)}
                    onBlur={() => {
                      const valor = Number(cantidad);
                      if (!Number.isInteger(valor) || valor < 1) setCantidad("1");
                      else if (valor > maximoPedido(productoActual)) setCantidad(String(maximoPedido(productoActual)));
                    }}
                    className="h-11 w-16 border-x border-gray-300 text-center outline-none"
                    aria-describedby="limite-stock"
                  />
                  <button
                    type="button"
                    aria-label="Aumentar cantidad"
                    onClick={() => setCantidad(String(Math.min(maximoPedido(productoActual), (Number(cantidad) || 0) + 1)))}
                    disabled={cantidadNumero >= maximoPedido(productoActual)}
                    className="h-11 w-11 rounded-r-lg text-lg font-semibold hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    +
                  </button>
                </div>
                <p id="limite-stock" className="mt-2 text-sm text-gray-500">
                  {esAPedido(productoActual)
                    ? (Number(productoActual.stock) > 0
                      ? `Hay ${productoActual.stock} en stock; si pedís más, el resto va a pedido.`
                      : "Producto a pedido: coordinamos la entrega por WhatsApp.")
                    : `Máximo disponible: ${productoActual.stock}`}
                </p>

                <button
                  type="button"
                  onClick={agregarAlCarrito}
                  disabled={agregando || !cantidadValida}
                  className="mt-5 w-full rounded-lg bg-[#28499a] px-6 py-3 font-semibold text-white transition hover:bg-[#1b3474] disabled:cursor-not-allowed disabled:bg-gray-400 sm:w-auto"
                >
                  {agregando ? "Agregando..." : "Agregar al carrito"}
                </button>
              </div>
            )}

            <a
              href={enlaceWhatsApp(mensajeProducto(productoActual, cantidadValida ? cantidadNumero : 1))}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-5 inline-flex w-full items-center justify-center rounded-lg bg-[#25D366] px-6 py-3 font-semibold text-white no-underline hover:bg-[#1ebe5b] sm:w-auto"
            >
              {disponible(productoActual) ? "Pedir por WhatsApp" : "Consultar por WhatsApp"}
            </a>

            {mensaje && (
              <div role="status" className="mt-6 rounded-lg bg-green-100 p-4 text-green-800">
                <p>{mensaje}</p>
                <Link href="/carrito" className="mt-2 inline-block font-semibold underline">
                  Ver carrito
                </Link>
              </div>
            )}

            {error && (
              <div role="alert" className="mt-6 rounded-lg bg-red-100 p-4 text-red-800">
                <p>{error}</p>
                {error.includes("Iniciá sesión") && (
                  <Link href="/login" className="mt-2 inline-block font-semibold underline">
                    Iniciar sesión
                  </Link>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </main>
  );
}
