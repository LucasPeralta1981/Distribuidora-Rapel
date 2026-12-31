"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { API_URL, authFetch, getCurrentUser } from "../../lib/api";
import { enlaceWhatsApp, mensajeCarrito } from "../../lib/whatsapp";
import { avisarCambioCarrito } from "../../lib/contadorCarrito";
import { esCombo } from "../../lib/combos.mjs";
import MiniaturaCarrito from "../../components/MiniaturaCarrito";
import { calcularEntrega, resumenEntregaCarrito } from "../../lib/entregas.mjs";
import { useOpcionesEntrega } from "../../lib/useEntregas";

function suscribirCambiosDeSesion(callback) {
  if (typeof window === "undefined") return () => {};
  window.addEventListener("storage", callback);
  return () => window.removeEventListener("storage", callback);
}

function obtenerSesion() {
  const usuario = getCurrentUser();
  return usuario ? JSON.stringify(usuario) : null;
}

async function obtenerCarrito(email, signal) {
  const respuesta = await authFetch(
    `${API_URL}/carrito/${encodeURIComponent(email)}`,
    { signal }
  );
  const datos = await respuesta.json();

  if (!respuesta.ok) {
    throw new Error(datos.detail || "No se pudo obtener el carrito.");
  }

  return datos;
}


export default function CarritoPage() {
  const router = useRouter();
  const [carrito, setCarrito] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [procesando, setProcesando] = useState(false);
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [codigoCupon, setCodigoCupon] = useState("");
  const opcionesEntrega = useOpcionesEntrega();
  const sesion = useSyncExternalStore(
    suscribirCambiosDeSesion,
    obtenerSesion,
    () => null
  );
  const usuario = sesion ? JSON.parse(sesion) : null;
  const clienteEmail = usuario?.email || "";

  // Mantiene al día el globito del carrito en el encabezado.
  useEffect(() => {
    if (carrito) avisarCambioCarrito(carrito);
  }, [carrito]);

  // ==========================================
  // CARGAR CARRITO
  // ==========================================

  async function cargarCarrito(email = clienteEmail) {
    try {
      setCargando(true);
      const datos = await obtenerCarrito(email || clienteEmail);
      setCarrito(datos);
      setError("");
    } catch (err) {
      console.error("Error cargando carrito:", err);

      setError(err.message || "No se pudo cargar el carrito.");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    if (!clienteEmail) return undefined;

    const controller = new AbortController();
    let activa = true;

    obtenerCarrito(clienteEmail, controller.signal)
      .then((datos) => {
        if (!activa) return;
        setCarrito(datos);
        setError("");
      })
      .catch((err) => {
        if (!activa) return;
        console.error("Error cargando carrito:", err);
        setError(err.message || "No se pudo cargar el carrito.");
      })
      .finally(() => {
        if (activa) setCargando(false);
      });

    return () => {
      activa = false;
      controller.abort();
    };
  }, [clienteEmail]);

  // ==========================================
  // CAMBIAR CANTIDAD
  // ==========================================

  async function cambiarCantidad(codigo, nuevaCantidad) {
    if (nuevaCantidad < 1) {
      return;
    }

    try {
      setProcesando(true);
      setError("");
      setMensaje("");

      const respuesta = await authFetch(
        `${API_URL}/carrito/cantidad/` +
          `${encodeURIComponent(clienteEmail)}/` +
          `${encodeURIComponent(codigo)}`,
        {
          method: "PUT",

          headers: {
            "Content-Type": "application/json",
          },

          body: JSON.stringify({
            cantidad: nuevaCantidad,
          }),
        }
      );

      const datos = await respuesta.json();

      if (!respuesta.ok) {
        throw new Error(
          datos.detail ||
            "No se pudo actualizar la cantidad"
        );
      }

      setCarrito(datos.carrito);

      setMensaje("Cantidad actualizada.");
    } catch (err) {
      console.error(err);

      setError(err.message);
    } finally {
      setProcesando(false);
    }
  }

  // ==========================================
  // ELIMINAR PRODUCTO
  // ==========================================

  async function eliminarProducto(codigo) {
    try {
      setProcesando(true);
      setError("");
      setMensaje("");

      const respuesta = await authFetch(
        `${API_URL}/carrito/item/` +
          `${encodeURIComponent(clienteEmail)}/` +
          `${encodeURIComponent(codigo)}`,
        {
          method: "DELETE",
        }
      );

      const datos = await respuesta.json();

      if (!respuesta.ok) {
        throw new Error(
          datos.detail ||
            "No se pudo eliminar el producto"
        );
      }

      setMensaje(
        "Producto eliminado correctamente."
      );

      await cargarCarrito(clienteEmail);
    } catch (err) {
      console.error(err);

      setError(err.message);
    } finally {
      setProcesando(false);
    }
  }

  // ==========================================
  // CUPÓN DE DESCUENTO (QA 29/12: el backend ya lo aceptaba, faltaba el campo)
  // ==========================================

  async function aplicarCupon(evento) {
    evento?.preventDefault();
    const codigo = codigoCupon.trim().toUpperCase();
    if (!codigo) return;
    try {
      setProcesando(true);
      setError("");
      setMensaje("");
      const respuesta = await authFetch(
        `${API_URL}/carrito/aplicar-cupon/${encodeURIComponent(clienteEmail)}/${encodeURIComponent(codigo)}`,
        { method: "POST" }
      );
      const datos = await respuesta.json().catch(() => ({}));
      if (!respuesta.ok) {
        throw new Error(typeof datos.detail === "string" ? datos.detail : "No se pudo aplicar el cupón.");
      }
      setCodigoCupon("");
      setMensaje(`Cupón ${datos.cupon || codigo} aplicado.`);
      await cargarCarrito(clienteEmail);
    } catch (err) {
      setError(err.message);
    } finally {
      setProcesando(false);
    }
  }

  async function quitarCupon() {
    try {
      setProcesando(true);
      setError("");
      setMensaje("");
      const respuesta = await authFetch(
        `${API_URL}/carrito/quitar-cupon/${encodeURIComponent(clienteEmail)}`,
        { method: "DELETE" }
      );
      if (!respuesta.ok) throw new Error("No se pudo quitar el cupón.");
      setMensaje("Cupón quitado.");
      await cargarCarrito(clienteEmail);
    } catch (err) {
      setError(err.message);
    } finally {
      setProcesando(false);
    }
  }

  // ==========================================
  // VACIAR CARRITO
  // ==========================================

  async function vaciarCarrito() {
    const confirmar = window.confirm(
      "¿Seguro que querés vaciar todo el carrito?"
    );

    if (!confirmar) {
      return;
    }

    try {
      setProcesando(true);
      setError("");
      setMensaje("");

      const respuesta = await authFetch(
        `${API_URL}/carrito/vaciar/` +
          `${encodeURIComponent(clienteEmail)}`,
        {
          method: "DELETE",
        }
      );

      const datos = await respuesta.json();

      if (!respuesta.ok) {
        throw new Error(
          datos.detail ||
            "No se pudo vaciar el carrito"
        );
      }

      setMensaje(
        "Carrito vaciado correctamente."
      );

      await cargarCarrito(clienteEmail);
    } catch (err) {
      console.error(err);

      setError(err.message);
    } finally {
      setProcesando(false);
    }
  }

  // ==========================================
  // CARGANDO
  // ==========================================

  if (!clienteEmail) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-5xl rounded-xl bg-white p-8 text-center shadow-sm">
          <h1 className="text-2xl font-bold">Iniciá sesión para ver tu carrito</h1>
          <Link href="/login" className="mt-5 inline-block rounded-lg text-sm bg-[#243f8c] px-5 py-2 text-white">
            Iniciar sesión
          </Link>
        </div>
      </main>
    );
  }

  if (cargando) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-5xl">
          <p>Cargando carrito…</p>
        </div>
      </main>
    );
  }

  // ==========================================
  // ERROR INICIAL
  // ==========================================

  if (error && !carrito) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-5xl">
          <p className="text-red-600">
            {error}
          </p>

          {getCurrentUser() ? (
            <button
              onClick={cargarCarrito}
              className="mt-4 rounded-lg text-sm bg-[#243f8c] px-5 py-2 text-white"
            >
              Reintentar
            </button>
          ) : (
            <Link
              href="/login"
              className="mt-4 inline-block rounded-lg text-sm bg-[#243f8c] px-5 py-2 text-white"
            >
              Iniciar sesión
            </Link>
          )}
        </div>
      </main>
    );
  }

  const items = carrito?.items || [];
  const hayNoDisponibles = items.some((item) => item.no_disponible);
  const resumenEntrega = resumenEntregaCarrito(items, opcionesEntrega);

  // ==========================================
  // PANTALLA
  // ==========================================

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="mx-auto max-w-5xl">

        {/* ENCABEZADO */}

        <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">

          <div>
            <h1 className="text-3xl font-bold">
              Mi carrito
            </h1>

            <p className="mt-2 text-gray-600">
              Cliente: {clienteEmail}
            </p>
          </div>

          <Link
            href="/productos"
            className="rounded-lg border bg-white px-5 py-2 text-center hover:bg-gray-100"
          >
            ← Seguir comprando
          </Link>
        </div>

        {/* MENSAJE OK */}

        {mensaje && (
          <div className="mb-6 rounded-lg bg-green-100 p-4 text-green-800">
            {mensaje}
          </div>
        )}

        {/* ERROR */}

        {error && (
          <div className="mb-6 rounded-lg bg-red-100 p-4 text-red-800">
            {error}
          </div>
        )}

        {/* CARRITO VACÍO */}

        {items.length === 0 ? (
          <div className="rounded-xl bg-white p-10 text-center shadow-sm">

            <h2 className="text-2xl font-semibold">
              Tu carrito está vacío
            </h2>

            <p className="mt-3 text-gray-600">
              Agregá productos para comenzar tu compra.
            </p>

            <Link
              href="/productos"
              className="mt-6 inline-block rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white"
            >
              Ver productos
            </Link>

          </div>
        ) : (

          <div className="grid gap-8 lg:grid-cols-3">

            {/* PRODUCTOS */}

            <div className="space-y-4 lg:col-span-2">

              {items.map((item) => (

                <div
                  key={item.codigo}
                  className="rounded-xl bg-white p-6 shadow-sm"
                >

                  <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">

                    {/* PRODUCTO */}

                    {esCombo(item) ? (
                      <div className="min-w-0">
                        <p className="text-sm font-semibold uppercase tracking-wide text-[#243f8c]">
                          Oferta del día{item.oferta_titulo ? ` · ${item.oferta_titulo}` : ""}
                        </p>
                        <h2 className="mt-1 text-xl font-semibold">{item.nombre}</h2>
                        {Array.isArray(item.componentes) && item.componentes.length > 0 && (
                          <ul className="mt-2 space-y-0.5 text-sm text-gray-600">
                            {item.componentes.map((componente) => (
                              <li key={componente.codigo}>
                                {componente.cantidad} x {componente.nombre}{" "}
                                <span className="text-xs text-gray-400">({componente.codigo})</span>
                              </li>
                            ))}
                          </ul>
                        )}
                        {item.no_disponible ? (
                          <p role="alert" className="mt-3 rounded-lg bg-red-50 p-2 text-sm font-medium text-red-700">
                            {item.mensaje || "Esta opción ya no está disponible. Quitala del carrito."}
                          </p>
                        ) : (
                          <p className="mt-2 text-gray-600">
                            Precio del combo: ${Number(item.precio).toLocaleString("es-AR")}
                          </p>
                        )}
                      </div>
                    ) : (
                    <div className="flex min-w-0 gap-4">

                      <MiniaturaCarrito codigo={item.codigo} nombre={item.nombre} imagen={item.imagen} categoria={item.categoria} />

                    <div className="min-w-0">

                      <p className="text-sm text-gray-500">
                        Código: {item.codigo}
                      </p>

                      <h2 className="mt-1 text-xl font-semibold">
                        {item.nombre}
                      </h2>

                      <p className="mt-2 text-gray-600">
                        SKU: {item.sku}
                      </p>

                      <p className="mt-2 text-gray-600">
                        Precio unitario: $
                        {Number(
                          item.precio
                        ).toLocaleString(
                          "es-AR"
                        )}
                      </p>

                      {(() => {
                        const entrega = calcularEntrega(item.entrega, opcionesEntrega);
                        if (!entrega) return null;
                        return (
                          <p className={`mt-2 text-sm font-medium ${entrega.tipo === "inmediato" ? "text-emerald-700" : "text-sky-800"}`} data-entrega={entrega.tipo}>
                            {entrega.tipo === "inmediato" ? entrega.titulo : entrega.detalle}
                          </p>
                        );
                      })()}

                    </div>
                    </div>
                    )}

                    {/* SUBTOTAL */}

                    <div className="sm:text-right">

                      <p className="text-lg font-semibold">
                        $
                        {Number(
                          item.subtotal
                        ).toLocaleString(
                          "es-AR"
                        )}
                      </p>

                      <p className="mt-1 text-gray-500">
                        Subtotal
                      </p>

                    </div>

                  </div>

                  {/* CONTROLES */}

                  <div className="mt-5 flex flex-col gap-4 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">

                    {/* CANTIDAD */}

                    <div className="flex items-center gap-3">

                      <span className="text-gray-600">
                        Cantidad:
                      </span>

                      <button
                        onClick={() =>
                          cambiarCantidad(
                            item.codigo,
                            item.cantidad - 1
                          )
                        }
                        disabled={
                          procesando ||
                          item.no_disponible ||
                          item.cantidad <= 1
                        }
                        className="h-9 w-9 rounded-lg border font-bold hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        −
                      </button>

                      <span className="min-w-8 text-center font-semibold">
                        {item.cantidad}
                      </span>

                      <button
                        onClick={() =>
                          cambiarCantidad(
                            item.codigo,
                            item.cantidad + 1
                          )
                        }
                        disabled={procesando || item.no_disponible}
                        className="h-9 w-9 rounded-lg border font-bold hover:bg-gray-100 disabled:opacity-40"
                      >
                        +
                      </button>

                    </div>

                    {/* ELIMINAR */}

                    <button
                      onClick={() =>
                        eliminarProducto(
                          item.codigo
                        )
                      }
                      disabled={procesando}
                      className="rounded-lg border border-red-300 px-4 py-2 text-red-600 hover:bg-red-50 disabled:opacity-50"
                    >
                      Eliminar
                    </button>

                  </div>

                </div>

              ))}

              {/* VACIAR */}

              <div className="flex justify-end">

                <button
                  onClick={vaciarCarrito}
                  disabled={procesando}
                  className="rounded-lg border border-red-400 px-5 py-2 text-red-600 hover:bg-red-50 disabled:opacity-50"
                >
                  Vaciar carrito
                </button>

              </div>

            </div>

            {/* RESUMEN */}

            <div>

              <div className="sticky top-6 rounded-xl bg-white p-6 shadow-sm">

                <h2 className="text-xl font-bold">
                  Resumen de compra
                </h2>

                <div className="mt-6 border-t pt-4">

                  <div className="flex justify-between">

                    <span className="text-gray-600">
                      Productos
                    </span>

                    <span>
                      {items.length}
                    </span>

                  </div>

                  {carrito?.cupon ? (
                    <div className="mt-4 flex items-center justify-between gap-2 text-sm">
                      <span className="text-green-700">
                        Cupón {carrito.cupon}
                        {" "}
                        <button type="button" onClick={quitarCupon} disabled={procesando} className="ml-1 text-xs text-gray-500 underline hover:text-red-600">
                          quitar
                        </button>
                      </span>
                      <span className="font-medium text-green-700">
                        −$ {Number(carrito?.descuento || 0).toLocaleString("es-AR")}
                      </span>
                    </div>
                  ) : (
                    items.length > 0 && (
                      <form onSubmit={aplicarCupon} className="mt-4 flex gap-2">
                        <label htmlFor="codigo-cupon" className="sr-only">Cupón de descuento</label>
                        <input
                          id="codigo-cupon"
                          value={codigoCupon}
                          onChange={(e) => setCodigoCupon(e.target.value)}
                          placeholder="¿Tenés un cupón?"
                          maxLength={40}
                          className="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm uppercase"
                        />
                        <button type="submit" disabled={procesando || !codigoCupon.trim()} className="rounded-lg border border-[#243f8c] px-3 py-2 text-sm font-semibold text-[#243f8c] disabled:opacity-50">
                          Aplicar
                        </button>
                      </form>
                    )
                  )}

                  <div className="mt-4 flex justify-between text-xl">

                    <span className="font-semibold">
                      Total
                    </span>

                    <span className="font-bold">
                      ${" "}
                      {Math.max(
                        0,
                        Number(carrito?.total || 0) - (carrito?.cupon ? Number(carrito?.descuento || 0) : 0)
                      ).toLocaleString(
                        "es-AR"
                      )}
                    </span>

                  </div>

                </div>

                {resumenEntrega && (
                  <div className="mt-4 rounded-lg bg-slate-50 p-3 text-sm" aria-label="Plazo de entrega">
                    <p className="font-semibold text-slate-800">{resumenEntrega.titulo}</p>
                    {resumenEntrega.tipo !== "inmediato" && <p className="mt-0.5 text-slate-600">{resumenEntrega.detalle}</p>}
                    {resumenEntrega.aviso && <p className="mt-0.5 text-xs text-slate-500">{resumenEntrega.aviso}</p>}
                  </div>
                )}

                {/* CHECKOUT */}

                <button
                  type="button"
                  onClick={() => router.push("/checkout")}
                  disabled={procesando || items.length === 0 || hayNoDisponibles}
                  className="mt-6 w-full rounded-lg text-sm bg-[#243f8c] px-5 py-2 text-center font-semibold text-white hover:bg-[#1f3a7d] disabled:cursor-not-allowed disabled:bg-gray-300 disabled:text-gray-600"
                >
                  Continuar compra
                </button>

                {items.length > 0 && (
                  <a
                    href={enlaceWhatsApp(mensajeCarrito(items, carrito?.total || 0))}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-3 block w-full rounded-lg bg-[#25D366] px-6 py-3 text-center font-semibold text-white no-underline hover:bg-[#1ebe5b]"
                  >
                    Enviar pedido por WhatsApp
                  </a>
                )}

                {hayNoDisponibles && (
                  <p role="alert" className="mt-3 text-center text-sm font-medium text-red-700">
                    Quitá del carrito las ofertas que ya no están disponibles para continuar.
                  </p>
                )}

                <p className="mt-3 text-center text-sm text-gray-500">
                  Revisá tu pedido y elegí el medio de pago en el siguiente paso.
                </p>

              </div>

            </div>

          </div>

        )}

      </div>
    </main>
  );
}
