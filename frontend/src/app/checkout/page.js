"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { desgloseIvaIncluido } from "../../lib/etapa1.mjs";
import { API_URL, authFetch, getCurrentUser } from "../../lib/api";
import { codigoError, medioInicial, nombreMedio, textoError } from "../../lib/etapa4.mjs";
import PagoTransferencia from "../../components/PagoTransferencia";
import { avisarCambioCarrito } from "../../lib/contadorCarrito";
import { armarDireccionEnvio, datosCheckoutDesdePerfil, direccionCompleta } from "../../lib/autocompletar.mjs";
import { detalleItems, esCombo } from "../../lib/combos.mjs";

// Si el backend todavía no tiene la Etapa 4, se ofrece lo de siempre.
const METODOS_LEGADOS = [
  { codigo: "EFECTIVO", nombre: "Efectivo", instrucciones: "Pago manual / efectivo." },
  { codigo: "MERCADOPAGO", nombre: "Mercado Pago", instrucciones: "Generar pago mediante Mercado Pago." },
];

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


export default function CheckoutPage() {
  const [carrito, setCarrito] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [procesando, setProcesando] = useState(false);

  const [medioPago, setMedioPago] = useState("EFECTIVO");
  const [tipoEntrega, setTipoEntrega] = useState("RETIRO");
  // Dirección de entrega por partes (para que el navegador la autocomplete);
  // la API la recibe como un solo texto.
  const [domicilio, setDomicilio] = useState({ calle: "", localidad: "", provincia: "", codigo_postal: "" });
  const direccionEnvio = armarDireccionEnvio(domicilio);
  // Lo que ya se sabe del cliente logueado (GET /clientes/{email}).
  const [perfil, setPerfil] = useState(null);
  const [facturacion, setFacturacion] = useState({ nombre: "", cuit: "" });
  const [tarifaEnvio, setTarifaEnvio] = useState(null);
  const [metodos, setMetodos] = useState(null);
  const [cuentaCorriente, setCuentaCorriente] = useState(null);

  const [error, setError] = useState("");
  const [pedidoCreado, setPedidoCreado] = useState(null);
  const sesion = useSyncExternalStore(
    suscribirCambiosDeSesion,
    obtenerSesion,
    () => null
  );
  const usuario = sesion ? JSON.parse(sesion) : null;
  const clienteEmail = usuario?.email || "";
  const subtotalProductos = Number(carrito?.total || 0);
  const descuentoEstimado = Number(carrito?.descuento || 0);
  // Descuento especial (cliente / marca / rubro) que el backend informa en el carrito.
  const descuentoEspecial = Number(carrito?.descuento_especial || 0);
  const baseImponibleEstimada = Math.max(0, subtotalProductos - descuentoEspecial - descuentoEstimado);
  // Los precios ya incluyen IVA: solo se informa el IVA contenido.
  const ivaIncluido = desgloseIvaIncluido(baseImponibleEstimada).iva;
  const costoEnvioEstimado = tipoEntrega === "ENVIO" ? Number(tarifaEnvio?.monto || 0) : 0;
  const totalEstimado = baseImponibleEstimada + costoEnvioEstimado;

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

      setError(
        err.message || "No se pudo cargar el carrito."
      );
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

  // Autocompletar con los datos de la cuenta, sin pisar lo que ya se escribió.
  useEffect(() => {
    if (!clienteEmail) return undefined;
    let activa = true;
    authFetch(`${API_URL}/clientes/${encodeURIComponent(clienteEmail)}`)
      .then(async (respuesta) => {
        const datos = respuesta.ok ? await respuesta.json().catch(() => null) : null;
        if (!activa || !datos) return;
        const conocido = datosCheckoutDesdePerfil(datos);
        setPerfil(conocido);
        setFacturacion((actual) => ({
          nombre: actual.nombre || conocido.nombre,
          cuit: actual.cuit || conocido.cuit,
        }));
        setDomicilio((actual) => ({
          calle: actual.calle || conocido.calle,
          localidad: actual.localidad || conocido.localidad,
          provincia: actual.provincia || conocido.provincia,
          codigo_postal: actual.codigo_postal || conocido.codigo_postal,
        }));
      })
      .catch(() => {});
    return () => {
      activa = false;
    };
  }, [clienteEmail]);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API_URL}/envios/tarifa`, { signal: controller.signal })
      .then(async (respuesta) => {
        const datos = await respuesta.json().catch(() => ({}));
        if (!respuesta.ok) throw new Error(datos.detail || "No se pudo consultar el envío.");
        setTarifaEnvio(datos);
      })
      .catch((err) => {
        if (err.name !== "AbortError") setTarifaEnvio({ configurada: false, activa: false, monto: null });
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!clienteEmail) return undefined;
    let activa = true;
    authFetch(`${API_URL}/pagos/metodos`)
      .then(async (respuesta) => {
        const datos = await respuesta.json().catch(() => ({}));
        if (!activa) return;
        const lista = respuesta.ok ? datos.metodos || [] : respuesta.status === 404 ? METODOS_LEGADOS : [];
        setMetodos(lista);
        setCuentaCorriente(respuesta.ok ? datos.cuenta_corriente || null : null);
        setMedioPago((actual) => medioInicial(lista, actual));
      })
      .catch(() => {
        if (!activa) return;
        setMetodos(METODOS_LEGADOS);
        setMedioPago((actual) => medioInicial(METODOS_LEGADOS, actual));
      });
    return () => {
      activa = false;
    };
  }, [clienteEmail]);

  const metodoElegido = (metodos || []).find((m) => m.codigo === medioPago);

  // ==========================================
  // CREAR PEDIDO
  // ==========================================

  async function solicitarCheckoutUrl(pedidoId) {
    const respuesta = await authFetch(
      `${API_URL}/pagos/crear-link/${encodeURIComponent(pedidoId)}`,
      { method: "POST" }
    );
    const datos = await respuesta.json();

    if (!respuesta.ok) {
      const error = new Error(textoError(datos.detail, "No se pudo generar el link de pago."));
      error.codigo = codigoError(datos.detail);
      throw error;
    }

    if (!datos.checkout_url) {
      throw new Error("Mercado Pago no devolvió una URL de pago.");
    }

    return datos.checkout_url;
  }

  async function continuarAPago(pedidoId) {
    try {
      setProcesando(true);
      setError("");
      const checkoutUrl = await solicitarCheckoutUrl(pedidoId);
      window.location.assign(checkoutUrl);
    } catch (err) {
      console.error("Error generando el pago:", err);
      setError(err.message || "No se pudo iniciar el pago.");
    } finally {
      setProcesando(false);
    }
  }

  async function crearPedido() {
    if (tipoEntrega === "ENVIO" && !domicilio.calle.trim()) {
      setError("Ingresá la dirección de entrega para continuar.");
      return;
    }

    try {
      setProcesando(true);
      setError("");

      const respuesta = await authFetch(
        `${API_URL}/pedidos/crear-desde-carrito`,
        {
          method: "POST",

          headers: {
            "Content-Type": "application/json",
          },

          body: JSON.stringify({
            cliente_email: clienteEmail,
            medio_pago: medioPago,
            cupon: carrito?.cupon || null,
            tipo_entrega: tipoEntrega,
            direccion_envio: tipoEntrega === "ENVIO" ? direccionEnvio.trim() : null,
            nombre_facturacion: facturacion.nombre.trim() || null,
            dni_cuit: facturacion.cuit.trim() || null,
            direccion_facturacion: (perfil && direccionCompleta({ direccion: perfil.calle, localidad: perfil.localidad, provincia: perfil.provincia })) || null,
          }),
        }
      );

      const datos = await respuesta.json();

      if (!respuesta.ok) {
        throw new Error(
          textoError(datos.detail, "No se pudo crear el pedido")
        );
      }

      if (!datos.pedido_id) {
        throw new Error("El backend no devolvió el número del pedido.");
      }

      setPedidoCreado(datos);
      avisarCambioCarrito();

      if (medioPago === "MERCADOPAGO") {
        const checkoutUrl = await solicitarCheckoutUrl(datos.pedido_id);
        window.location.assign(checkoutUrl);
      }
    } catch (err) {
      console.error("Error creando pedido:", err);

      setError(
        err.message || "No se pudo crear el pedido."
      );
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
          <h1 className="text-2xl font-bold">Iniciá sesión para continuar con la compra</h1>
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
          <p>Cargando datos de compra…</p>
        </div>
      </main>
    );
  }

  // ==========================================
  // PEDIDO CREADO
  // ==========================================

  if (pedidoCreado) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-3xl">

          <div className="rounded-2xl bg-white p-8 shadow-sm">

            {error && (
              <div role="alert" className="mb-6 rounded-lg bg-red-100 p-4 text-red-800">
                {error}
              </div>
            )}

            <div className="mb-6 rounded-lg bg-green-100 p-5 text-green-800">
              <h1 className="text-2xl font-bold">
                Pedido creado correctamente
              </h1>

              <p className="mt-2">
                Tu pedido fue registrado en R.A.P.E.L.
              </p>
            </div>

            <div className="space-y-4">

              <div>
                <p className="text-sm text-gray-500">
                  Número de pedido
                </p>

                <p className="font-mono font-semibold">
                  {pedidoCreado.pedido_id}
                </p>
              </div>

              <div>
                <p className="text-sm text-gray-500">
                  Medio de pago
                </p>

                <p className="font-semibold">
                  {nombreMedio(pedidoCreado.medio_pago || medioPago)}
                </p>
                {metodoElegido?.instrucciones && (
                  <p className="mt-1 text-sm text-gray-500">{metodoElegido.instrucciones}</p>
                )}
              </div>

              <div>
                <p className="text-sm text-gray-500">
                  Estado del pedido
                </p>

                <p className="font-semibold text-orange-600">
                  {pedidoCreado.estado || "PENDIENTE"}
                </p>
              </div>

              <div>
                <p className="text-sm text-gray-500">
                  Estado del pago
                </p>

                <p className="font-semibold text-orange-600">
                  {pedidoCreado.estado_pago || "PENDIENTE"}
                </p>
              </div>

              <div className="border-t pt-5">

                <p className="text-sm text-gray-500">
                  Total
                </p>

                <p className="text-3xl font-bold">
                  $
                  {Number(
                    pedidoCreado.total || 0
                  ).toLocaleString("es-AR")}
                </p>
                {Number(pedidoCreado.costo_envio || 0) > 0 && <p className="mt-2 text-sm text-gray-600">Incluye envío: ${Number(pedidoCreado.costo_envio).toLocaleString("es-AR")}</p>}

              </div>

            </div>

            {(pedidoCreado.medio_pago || medioPago) === "TRANSFERENCIA" && (
              <PagoTransferencia pedidoId={pedidoCreado.pedido_id} />
            )}

            {(pedidoCreado.medio_pago || medioPago) === "CUENTA_CORRIENTE" && (
              <p className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
                Pedido confirmado a tu cuenta corriente: ya lo empezamos a preparar. Podés ver el saldo y el vencimiento en Mis pedidos → Mi cuenta corriente.
              </p>
            )}

            <div className="mt-8 flex flex-col gap-3 sm:flex-row">

              {medioPago === "MERCADOPAGO" && (
                <button
                  type="button"
                  onClick={() => continuarAPago(pedidoCreado.pedido_id)}
                  disabled={procesando}
                  className="rounded-lg text-sm bg-[#243f8c] px-5 py-2 text-center font-semibold text-white hover:bg-[#1f3a7d] disabled:cursor-not-allowed disabled:bg-gray-400"
                >
                  {procesando ? "Conectando con Mercado Pago..." : "Pagar con Mercado Pago"}
                </button>
              )}

              <Link
                href="/productos"
                className="rounded-lg border px-5 py-3 text-center hover:bg-gray-100"
              >
                Seguir comprando
              </Link>

              <Link
                href={`/pedidos/${pedidoCreado.pedido_id}`}
                className="rounded-lg text-sm bg-[#243f8c] px-5 py-2 text-center font-semibold text-white hover:bg-[#1f3a7d]"
              >
                Ver pedido
              </Link>

            </div>

          </div>

        </div>
      </main>
    );
  }

  // ==========================================
  // CARRITO VACÍO
  // ==========================================

  if (!carrito || !carrito.items || carrito.items.length === 0) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-3xl">

          <div className="rounded-2xl bg-white p-8 text-center shadow-sm">

            <h1 className="text-2xl font-bold">
              No hay productos para comprar
            </h1>

            <p className="mt-3 text-gray-600">
              Tu carrito está vacío.
            </p>

            <Link
              href="/productos"
              className="mt-6 inline-block rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white"
            >
              Ver productos
            </Link>

          </div>

        </div>
      </main>
    );
  }

  // ==========================================
  // PANTALLA CHECKOUT
  // ==========================================

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">

      <div className="mx-auto max-w-5xl">

        {/* ENCABEZADO */}

        <div className="mb-8">

          <Link
            href="/carrito"
            className="text-sm text-gray-600 hover:text-black"
          >
            ← Volver al carrito
          </Link>

          <h1 className="mt-4 text-3xl font-bold">
            Confirmar compra
          </h1>

          <p className="mt-2 text-gray-600">
            Cliente: {clienteEmail}
          </p>

        </div>

        {/* ERROR */}

        {error && (
          <div className="mb-6 rounded-lg bg-red-100 p-4 text-red-800">
            {error}
          </div>
        )}

        <div className="grid gap-8 lg:grid-cols-3">

          {/* PRODUCTOS */}

          <div className="space-y-4 lg:col-span-2">

            <div className="rounded-xl bg-white p-6 shadow-sm">

              <h2 className="text-xl font-bold">
                Productos
              </h2>

              <div className="mt-5 space-y-4">

                {carrito.items.map((item) => (

                  <div
                    key={item.codigo}
                    className="flex items-center justify-between border-b pb-4"
                  >

                    <div>

                      <p className="font-semibold">
                        {item.nombre}
                      </p>

                      {esCombo(item) ? (
                        <>
                          <p className="text-xs font-semibold uppercase tracking-wide text-[#243f8c]">Oferta del día · combo</p>
                          {detalleItems(item.componentes) && (
                            <p className="text-sm text-gray-500">{detalleItems(item.componentes)}</p>
                          )}
                          {item.no_disponible && (
                            <p role="alert" className="text-sm font-medium text-red-700">{item.mensaje}</p>
                          )}
                        </>
                      ) : (
                        <p className="text-sm text-gray-500">
                          Código: {item.codigo}
                        </p>
                      )}

                      <p className="text-sm text-gray-500">
                        Cantidad: {item.cantidad}
                      </p>

                    </div>

                    <p className="font-semibold">
                      $
                      {Number(
                        item.subtotal
                      ).toLocaleString("es-AR")}
                    </p>

                  </div>

                ))}

              </div>

            </div>

            {/* DATOS DEL CLIENTE (autocompletados desde la cuenta) */}

            <div className="rounded-xl bg-white p-6 shadow-sm">
              <h2 className="text-xl font-bold">Tus datos</h2>
              <p className="mt-2 text-sm text-gray-500">Los completamos con los datos de tu cuenta. Podés corregirlos para la factura.</p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">{perfil?.empresa ? "Nombre o razón social" : "Nombre y apellido"}
                  <input maxLength={120} name="name" autoComplete={perfil?.empresa ? "organization" : "name"} value={facturacion.nombre} onChange={(e) => setFacturacion((f) => ({ ...f, nombre: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" placeholder="Para el comprobante" />
                </label>
                <label className="block text-sm font-medium text-slate-700">DNI / CUIT (opcional)
                  <input maxLength={13} name="dni-cuit" autoComplete="off" inputMode="numeric" value={facturacion.cuit} onChange={(e) => setFacturacion((f) => ({ ...f, cuit: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" placeholder="20-12345678-6" />
                </label>
                <label className="block text-sm font-medium text-slate-700">Email
                  <input type="email" name="email" autoComplete="email" value={clienteEmail} readOnly className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 bg-slate-50 text-slate-600" />
                </label>
                <label className="block text-sm font-medium text-slate-700">Teléfono
                  <input type="tel" name="tel" autoComplete="tel" value={perfil?.telefono || ""} readOnly placeholder="Sin teléfono en tu cuenta" className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 bg-slate-50 text-slate-600" />
                </label>
              </div>
            </div>

            {/* ENTREGA */}

            <div className="rounded-xl bg-white p-6 shadow-sm">
              <h2 className="text-xl font-bold">Entrega</h2>
              <p className="mt-2 text-sm text-gray-500">Elegí cómo recibir tu pedido. La tarifa se toma de la configuración de R.A.P.E.L.</p>
              <div className="mt-5 space-y-3">
                <label className="flex cursor-pointer items-start gap-3 rounded-lg border p-4 hover:bg-gray-50">
                  <input type="radio" name="tipo_entrega" value="RETIRO" checked={tipoEntrega === "RETIRO"} onChange={() => setTipoEntrega("RETIRO")} className="mt-1" />
                  <span><strong className="block">Retiro</strong><span className="text-sm text-gray-500">Sin cargo de envío.</span></span>
                </label>
                <label className={`flex items-start gap-3 rounded-lg border p-4 ${tarifaEnvio?.activa ? "cursor-pointer hover:bg-gray-50" : "cursor-not-allowed bg-slate-50 opacity-70"}`}>
                  <input type="radio" name="tipo_entrega" value="ENVIO" disabled={!tarifaEnvio?.activa} checked={tipoEntrega === "ENVIO"} onChange={() => setTipoEntrega("ENVIO")} className="mt-1" />
                  <span><strong className="block">Envío a domicilio</strong><span className="text-sm text-gray-500">{tarifaEnvio?.activa ? `Tarifa fija: $${Number(tarifaEnvio.monto).toLocaleString("es-AR")}` : "Disponible cuando R.A.P.E.L configure la tarifa."}</span></span>
                </label>
              </div>
              {tipoEntrega === "ENVIO" && (
                <fieldset className="mt-4 grid gap-3 sm:grid-cols-2">
                  <legend className="sr-only">Dirección de entrega</legend>
                  <label className="block text-sm font-medium text-slate-700 sm:col-span-2">Calle y número
                    <input required maxLength={200} name="street-address" autoComplete="shipping street-address" value={domicilio.calle} onChange={(e) => setDomicilio((d) => ({ ...d, calle: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" placeholder="Ej.: Los Crespones 2848" />
                  </label>
                  <label className="block text-sm font-medium text-slate-700">Localidad
                    <input maxLength={60} name="address-level2" autoComplete="shipping address-level2" value={domicilio.localidad} onChange={(e) => setDomicilio((d) => ({ ...d, localidad: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" placeholder="Ej.: Tandil" />
                  </label>
                  <label className="block text-sm font-medium text-slate-700">Provincia
                    <input maxLength={40} name="address-level1" autoComplete="shipping address-level1" value={domicilio.provincia} onChange={(e) => setDomicilio((d) => ({ ...d, provincia: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" placeholder="Ej.: Buenos Aires" />
                  </label>
                  <label className="block text-sm font-medium text-slate-700">Código postal
                    <input maxLength={10} name="postal-code" autoComplete="shipping postal-code" inputMode="text" value={domicilio.codigo_postal} onChange={(e) => setDomicilio((d) => ({ ...d, codigo_postal: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" placeholder="Ej.: 7000" />
                  </label>
                  {perfil?.telefono && <p className="self-end text-xs text-slate-500 sm:pb-2">Te avisamos al {perfil.telefono}.</p>}
                </fieldset>
              )}
            </div>

            {/* MEDIO DE PAGO */}

            <div className="rounded-xl bg-white p-6 shadow-sm">

              <h2 className="text-xl font-bold">
                Medio de pago
              </h2>

              <p className="mt-2 text-sm text-gray-500">
                Seleccioná cómo vas a realizar el pago.
              </p>

              <div className="mt-5 space-y-3">
                {metodos === null && <p className="text-sm text-gray-500">Cargando medios de pago…</p>}
                {metodos !== null && metodos.length === 0 && (
                  <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
                    No hay medios de pago disponibles en este momento. Escribinos por WhatsApp.
                  </p>
                )}
                {(metodos || []).map((metodo) => (
                  <label key={metodo.codigo} className="flex cursor-pointer items-center gap-3 rounded-lg border p-4 hover:bg-gray-50">
                    <input
                      type="radio"
                      name="medio_pago"
                      value={metodo.codigo}
                      checked={medioPago === metodo.codigo}
                      onChange={(e) => setMedioPago(e.target.value)}
                    />
                    <div>
                      <p className="font-semibold">{metodo.nombre || nombreMedio(metodo.codigo)}</p>
                      {metodo.instrucciones && <p className="text-sm text-gray-500">{metodo.instrucciones}</p>}
                      {metodo.codigo === "CUENTA_CORRIENTE" && cuentaCorriente && (
                        <p className="text-sm text-gray-500">
                          Disponible: ${Number(cuentaCorriente.disponible || 0).toLocaleString("es-AR")}
                        </p>
                      )}
                    </div>
                  </label>
                ))}
              </div>

            </div>

          </div>

          {/* RESUMEN */}

          <div>

            <div className="sticky top-6 rounded-xl bg-white p-6 shadow-sm">

              <h2 className="text-xl font-bold">
                Resumen
              </h2>

              <div className="mt-6 space-y-4 border-t pt-5">

                <div className="flex justify-between">

                  <span className="text-gray-600">
                    Productos
                  </span>

                  <span>
                    {carrito.items.length}
                  </span>

                </div>

                <div className="flex justify-between">

                  <span className="text-gray-600">
                    Subtotal
                  </span>

                  <span>
                    $
                    {subtotalProductos.toLocaleString("es-AR")}
                  </span>

                </div>

                {descuentoEspecial > 0 && <div className="flex justify-between text-green-700"><span>Tu descuento especial</span><span>− ${descuentoEspecial.toLocaleString("es-AR")}</span></div>}

                {descuentoEstimado > 0 && <div className="flex justify-between text-green-700"><span>Descuento</span><span>− ${descuentoEstimado.toLocaleString("es-AR")}</span></div>}

                <div className="flex justify-between text-sm"><span className="text-gray-500">IVA incluido (21%)</span><span className="text-gray-500">${ivaIncluido.toLocaleString("es-AR")}</span></div>

                <div className="flex justify-between text-sm"><span className="text-gray-600">Envío</span><span>{tipoEntrega === "ENVIO" ? `$${costoEnvioEstimado.toLocaleString("es-AR")}` : "Retiro sin cargo"}</span></div>

                <div className="border-t pt-4">

                  <div className="flex justify-between text-xl">

                    <span className="font-semibold">
                      Total
                    </span>

                    <span className="font-bold">
                      ${totalEstimado.toLocaleString("es-AR")}
                    </span>

                  </div>

                </div>

              </div>

              <button
                onClick={crearPedido}
                disabled={procesando || !medioPago}
                className="mt-6 w-full rounded-lg text-sm bg-[#243f8c] px-5 py-2 font-semibold text-white hover:bg-[#1f3a7d] disabled:cursor-not-allowed disabled:bg-gray-400"
              >
                {procesando
                  ? (medioPago === "MERCADOPAGO" ? "Preparando pago..." : "Creando pedido...")
                  : (medioPago === "MERCADOPAGO" ? "Crear pedido y pagar" : "Confirmar pedido")}
              </button>

              <p className="mt-3 text-center text-sm text-gray-500">
                {medioPago === "MERCADOPAGO"
                  ? "Se registrará tu pedido y continuarás a Mercado Pago para pagar."
                  : medioPago === "TRANSFERENCIA"
                    ? "Al confirmar, te mostramos los datos para transferir y podés subir el comprobante."
                    : medioPago === "CUENTA_CORRIENTE"
                      ? "Al confirmar, el total se carga a tu cuenta corriente con el plazo de pago acordado."
                      : "Al confirmar, se registrará tu pedido."}
              </p>

            </div>

          </div>

        </div>

      </div>

    </main>
  );
}
