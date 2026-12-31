"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { API_URL, authFetch, getCurrentUser } from "../../../lib/api";
import ImagenProducto from "../../../lib/ImagenProducto";
import { enlaceWhatsApp, mensajeProducto } from "../../../lib/whatsapp";
import { disponible, etiquetaStock, maximoPedido, esAPedido, esSoloConsulta } from "../../../lib/stock";
import { calcularEntrega } from "../../../lib/entregas.mjs";
import { useOpcionesEntrega } from "../../../lib/useEntregas";
import { marcaVisible } from "../../../lib/catalogo.mjs";
import { useConfiguracionPublica } from "../../../lib/configuracion";
import { formatearPrecio } from "../../../lib/tienda.mjs";
import { registrarActividad } from "../../../lib/actividad";
import { avisarCambioCarrito } from "../../../lib/contadorCarrito";
import LogoMarca from "../../../components/LogoMarca";
import { IconoCarrito, IconoWhatsApp } from "../../../components/Iconos";
import PrecioSoloAdmin, { useEsAdmin } from "../../../components/PrecioSoloAdmin";
import { pedidoAdmin } from "../../../lib/admin";
import { precioDeRespuestaAdmin, precioSoloAdmin } from "../../../lib/tienda.mjs";


export default function ProductoDetalle() {
  const params = useParams();
  const codigo = params.codigo;

  const [producto, setProducto] = useState(null);
  const [cantidad, setCantidad] = useState("1");
  const [cargando, setCargando] = useState(true);
  const [agregando, setAgregando] = useState(false);
  const [mensaje, setMensaje] = useState("");
  const [error, setError] = useState("");
  const configuracion = useConfiguracionPublica();
  const opcionesEntrega = useOpcionesEntrega();
  const esAdmin = useEsAdmin();
  // Respaldo sólo para el ADMIN: si la ficha pública no trajo el precio de un
  // producto "solo consulta", se lee del listado del panel (con su token).
  const [precioAdmin, setPrecioAdmin] = useState({ codigo: null, precio: null });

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

  const faltaPrecioAdmin = Boolean(
    esAdmin && producto && String(producto.codigo) === String(codigo)
    && (producto.venta_habilitada === false || producto.solo_consulta)
    && precioSoloAdmin(producto, true) == null
  );

  useEffect(() => {
    if (!faltaPrecioAdmin) return undefined;
    let activa = true;
    const q = encodeURIComponent(String(codigo));
    (async () => {
      let resultado = await pedidoAdmin(`/productos/admin/sugerencias?q=${q}&limite=5&estado=todos`);
      let precio = resultado.ok ? precioDeRespuestaAdmin(resultado.datos, codigo) : null;
      if (precio == null) {
        resultado = await pedidoAdmin(`/productos/admin/listado?buscar=${q}&limite=20&estado=todos&facetas=false`);
        precio = resultado.ok ? precioDeRespuestaAdmin(resultado.datos, codigo) : null;
      }
      if (activa) setPrecioAdmin({ codigo: String(codigo), precio });
    })();
    return () => {
      activa = false;
    };
  }, [faltaPrecioAdmin, codigo]);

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

      setMensaje(datos.mensaje || "Producto agregado al carrito.");
      avisarCambioCarrito(datos?.carrito);
      registrarActividad("agregar_carrito", { producto: producto.codigo });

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
      <main className="mx-auto max-w-6xl px-4 py-8 text-sm text-slate-500 sm:px-6">
        <p>Cargando producto…</p>
      </main>
    );
  }

  if (error && !productoActual) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <p className="text-red-700">{error}</p>

        <Link
          href="/productos"
          className="btn btn-secundario btn-sm mt-4"
        >
          ← Volver a productos
        </Link>
      </main>
    );
  }

  if (!productoActual) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <p>Producto no encontrado.</p>
      </main>
    );
  }

  const marca = marcaVisible(productoActual);
  const consulta = esSoloConsulta(productoActual) || productoActual.precio == null;
  const numeroWhatsApp = configuracion.whatsapp_numero;
  // Plazo de entrega con la hora actual de Argentina. Si piden más que el
  // stock propio, manda el plazo del proveedor.
  const stockPropio = Number(productoActual.stock) || 0;
  const cantidadPedida = Number(cantidad) || 1;
  const entregaVigente = !consulta && productoActual.entrega_si_falta && cantidadPedida > stockPropio
    ? productoActual.entrega_si_falta
    : (consulta ? null : productoActual.entrega);
  const entrega = calcularEntrega(entregaVigente, opcionesEntrega);

  return (
    <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
      <nav aria-label="Ruta de navegación" className="text-xs text-slate-500">
        <Link href="/" className="hover:text-[#243f8c]">Inicio</Link>
        <span aria-hidden="true" className="mx-1.5">/</span>
        <Link href="/productos" className="hover:text-[#243f8c]">Productos</Link>
        {productoActual.categoria && (
          <>
            <span aria-hidden="true" className="mx-1.5">/</span>
            <Link href={`/productos?categoria=${encodeURIComponent(productoActual.categoria)}`} className="hover:text-[#243f8c]">
              {productoActual.categoria}
            </Link>
          </>
        )}
      </nav>

      <div className="mt-4 grid gap-6 rounded-2xl border border-slate-200/80 bg-white p-4 sm:p-6 md:grid-cols-2 md:gap-10">
        <div className="relative aspect-square overflow-hidden rounded-xl bg-white">
          <ImagenProducto
            src={productoActual.imagen}
            alt={productoActual.nombre}
            categoria={productoActual.categoria}
            sizes="(max-width: 768px) 100vw, 50vw"
            padding="p-4 sm:p-8"
          />
        </div>

        <div className="flex flex-col">
          <div className="flex min-h-9 flex-wrap items-center gap-3">
            {marca && <LogoMarca nombre={marca} alto={30} />}
            {productoActual.categoria && (
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">{productoActual.categoria}</span>
            )}
          </div>

          <h1 className="mt-3 text-2xl font-bold leading-tight text-slate-900 sm:text-[1.75rem]">
            {productoActual.nombre}
          </h1>

          <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-500">
            <div className="flex gap-1">
              <dt>Código:</dt>
              <dd className="font-mono text-slate-700">{productoActual.codigo}</dd>
            </div>
            {productoActual.sku && productoActual.sku !== productoActual.codigo && (
              <div className="flex gap-1">
                <dt>SKU:</dt>
                <dd className="font-mono text-slate-700">{productoActual.sku}</dd>
              </div>
            )}
            {marca && (
              <div className="flex gap-1">
                <dt>Marca:</dt>
                <dd className="text-slate-700">{marca}</dd>
              </div>
            )}
          </dl>

          <div className="mt-5 rounded-xl bg-slate-50 p-4">
            {productoActual.precio_tipo === "MAYORISTA" && (
              <p className="text-xs font-semibold uppercase text-[#243f8c]">Precio mayorista</p>
            )}
            <p className="text-3xl font-bold text-slate-900">
              {consulta ? "Consultar precio" : formatearPrecio(productoActual.precio)}
            </p>
            {consulta && (
              <PrecioSoloAdmin
                producto={productoActual}
                precioExtra={precioAdmin.codigo === String(productoActual.codigo) ? precioAdmin.precio : null}
                variante="detalle"
              />
            )}
            <p className={`mt-2 inline-flex w-fit items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${disponible(productoActual) ? (entrega && entrega.tipo !== "inmediato" ? "bg-sky-100 text-sky-800" : "bg-emerald-100 text-emerald-800") : consulta ? "bg-slate-200 text-slate-700" : "bg-red-100 text-red-800"}`}>
              {disponible(productoActual) && entrega ? entrega.titulo : etiquetaStock(productoActual)}
            </p>
            {disponible(productoActual) && entrega && entrega.tipo !== "inmediato" && (
              <p className="mt-1.5 text-sm text-slate-600" data-entrega={entrega.tipo}>{entrega.detalle}</p>
            )}

            {disponible(productoActual) && (
              <div className="mt-4">
                <label htmlFor="cantidad" className="mb-1.5 block text-sm font-medium text-slate-700">
                  Cantidad
                </label>
                <div className="flex flex-wrap items-center gap-3">
                  <div className="flex w-fit items-center rounded-lg border border-slate-300 bg-white">
                    <button
                      type="button"
                      aria-label="Disminuir cantidad"
                      onClick={() => setCantidad(String(Math.max(1, (Number(cantidad) || 1) - 1)))}
                      disabled={cantidadNumero <= 1}
                      className="h-9 w-9 rounded-l-lg text-lg text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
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
                      className="h-9 w-14 border-x border-slate-300 text-center text-sm outline-none"
                      aria-describedby="limite-stock"
                    />
                    <button
                      type="button"
                      aria-label="Aumentar cantidad"
                      onClick={() => setCantidad(String(Math.min(maximoPedido(productoActual), (Number(cantidad) || 0) + 1)))}
                      disabled={cantidadNumero >= maximoPedido(productoActual)}
                      className="h-9 w-9 rounded-r-lg text-lg text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      +
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={agregarAlCarrito}
                    disabled={agregando || !cantidadValida}
                    className="btn btn-primario px-5"
                  >
                    <IconoCarrito className="h-4 w-4" />
                    {agregando ? "Agregando…" : "Agregar al carrito"}
                  </button>
                </div>
                <p id="limite-stock" className="mt-2 text-xs text-slate-500">
                  {esAPedido(productoActual)
                    ? (stockPropio > 0
                      ? `Hay ${productoActual.stock} con entrega inmediata${productoActual.entrega_si_falta ? "; si pedís más, el resto llega según el plazo de arriba." : "."}`
                      : (entrega ? "Te avisamos por WhatsApp cuando esté listo." : "Coordinamos la entrega por WhatsApp."))
                    : `Máximo disponible: ${productoActual.stock}`}
                </p>
              </div>
            )}

            <a
              href={enlaceWhatsApp(mensajeProducto(productoActual, cantidadValida ? cantidadNumero : 1), numeroWhatsApp)}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-whatsapp mt-4 px-5"
            >
              <IconoWhatsApp className="h-4 w-4" />
              {disponible(productoActual) ? "Pedir por WhatsApp" : "Consultar por WhatsApp"}
            </a>
          </div>

          {mensaje && (
            <div role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
              <p>{mensaje}</p>
              <Link href="/carrito" className="mt-1 inline-block font-semibold underline">
                Ver carrito
              </Link>
            </div>
          )}

          {error && (
            <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
              <p>{error}</p>
              {error.includes("Iniciá sesión") && (
                <p className="mt-1">
                  <Link href="/login" className="font-semibold underline">
                    Iniciar sesión
                  </Link>
                  {" o "}
                  <Link href="/registro" className="font-semibold underline">
                    crear una cuenta
                  </Link>
                </p>
              )}
            </div>
          )}

          <div className="mt-6 border-t border-slate-100 pt-5">
            <h2 className="mb-2 text-base font-semibold text-slate-900">Descripción</h2>
            <p className="whitespace-pre-line text-sm leading-6 text-slate-700">
              {productoActual.descripcion || "Consultanos para conocer más detalles de este producto."}
            </p>
          </div>
        </div>
      </div>
    </main>
  );
}
