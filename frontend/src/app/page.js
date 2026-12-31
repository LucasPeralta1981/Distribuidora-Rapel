"use client";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import { API_URL, getCurrentUser } from "../lib/api";
import { CATEGORIAS } from "../lib/categorias";
import { useConfiguracionPublica } from "../lib/configuracion";
import OfertasCarrusel from "../lib/OfertasCarrusel";
import { enlaceWhatsAppA } from "../lib/tienda.mjs";
import { useAgregarAlCarrito } from "../lib/useAgregarAlCarrito";
import Aviso from "../components/Aviso";
import { IconoFlecha, IconoWhatsApp } from "../components/Iconos";
import SeccionMarcas, { Encabezado } from "../components/SeccionMarcas";
import SeccionVideos from "../components/SeccionVideos";
import FranjaTandil from "../components/FranjaTandil";
import TarjetaProducto, { GrillaProductos } from "../components/TarjetaProducto";

// La portada pide sólo los destacados que muestra (no el catálogo).
const MAXIMO_DESTACADOS = 12;

async function fetchProductosDestacados(signal) {
  const usuario = getCurrentUser();
  const headers = usuario?.token ? { Authorization: `Bearer ${usuario.token}` } : undefined;
  const response = await fetch(`${API_URL}/productos/destacados?limite=${MAXIMO_DESTACADOS}`, { headers, signal });
  if (!response.ok) throw new Error("Error al cargar productos");
  const productos = await response.json();
  if (!Array.isArray(productos)) throw new Error("Respuesta de catálogo inválida");
  return productos.slice(0, MAXIMO_DESTACADOS);
}

export default function Home() {
  const [productos, setProductos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorProductos, setErrorProductos] = useState(false);
  const { agregar, agregando, aviso, cerrarAviso } = useAgregarAlCarrito();
  const configuracion = useConfiguracionPublica();

  useEffect(() => {
    let activa = true;
    const controlador = new AbortController();
    const timeoutId = window.setTimeout(() => controlador.abort(), 8000);

    fetchProductosDestacados(controlador.signal)
      .then((data) => {
        if (activa) setProductos(data);
      })
      .catch((error) => {
        if (!activa) return;
        if (error.name !== "AbortError") console.error("Error cargando destacados:", error);
        setErrorProductos(true);
      })
      .finally(() => {
        window.clearTimeout(timeoutId);
        if (activa) setLoading(false);
      });

    return () => {
      activa = false;
      window.clearTimeout(timeoutId);
      controlador.abort();
    };
  }, []);

  return (
    <main>
      {/* HERO con la imagen del almacén EMTOP */}
      <section className="relative isolate overflow-hidden bg-[#13254f]">
        <Image
          src="/almacen_emtop.webp"
          alt=""
          fill
          priority
          sizes="100vw"
          className="-z-20 object-cover object-center"
        />
        <div aria-hidden="true" className="absolute inset-0 -z-10 bg-gradient-to-r from-[#0d1b3d]/90 via-[#16306e]/70 to-[#243f8c]/20" />
        <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 sm:py-20 lg:py-24">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#9fdcef]">R.A.P.E.L · Tandil</p>
            <h1 className="mt-3 text-[2rem] font-extrabold leading-[1.1] text-white sm:text-5xl">
              Herramientas, lubricantes, neumáticos y repuestos
            </h1>
            <p className="mt-4 max-w-xl text-base text-slate-100/90 sm:text-lg">
              Todo lo que necesitás para tu vehículo, taller o empresa, con atención personalizada.
            </p>
            <div className="mt-7 flex flex-wrap gap-2.5">
              <Link href="/productos" className="btn bg-white px-5 text-[#243f8c] hover:bg-slate-100">
                Ver productos <IconoFlecha className="h-4 w-4" />
              </Link>
              {configuracion.whatsapp_activo && (
                <a
                  href={enlaceWhatsAppA(configuracion.whatsapp_numero, configuracion.whatsapp_mensaje)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-whatsapp px-5"
                >
                  <IconoWhatsApp className="h-4 w-4" /> Consultar por WhatsApp
                </a>
              )}
            </div>
            <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-100/85">
              <li className="flex items-center gap-2"><Punto /> Compra online</li>
              <li className="flex items-center gap-2"><Punto /> Entrega en el día o al día siguiente</li>
              <li className="flex items-center gap-2"><Punto /> Atención por WhatsApp</li>
            </ul>
          </div>
        </div>
      </section>

      {/* OFERTAS DEL DÍA (se oculta sola si no hay ofertas o el backend no responde) */}
      <OfertasCarrusel />

      {/* CATEGORÍAS CON FOTO */}
      <section aria-labelledby="titulo-categorias" className="mx-auto max-w-7xl px-4 pt-10 sm:px-6">
        <Encabezado
          id="titulo-categorias"
          titulo="Categorías"
          bajada="Encontrá rápido lo que necesitás."
          accion={<Link href="/productos" className="text-sm font-semibold text-[#243f8c] hover:underline">Ver todo</Link>}
        />
        <ul className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-3 lg:grid-cols-9">
          {CATEGORIAS.map((categoria) => (
            <li key={categoria.nombre}>
              <Link
                href={`/productos?categoria=${encodeURIComponent(categoria.nombre)}`}
                className="group flex h-full flex-col overflow-hidden rounded-xl border border-slate-200/80 bg-white transition hover:border-[#243f8c]/40 hover:shadow-[0_6px_18px_rgba(15,23,42,0.08)]"
              >
                <span className="relative block aspect-[4/3] bg-white">
                  <Image
                    src={categoria.imagen}
                    alt=""
                    fill
                    sizes="(max-width: 640px) 50vw, (max-width: 1024px) 33vw, 12vw"
                    className="object-contain p-3 transition duration-300 group-hover:scale-105"
                  />
                </span>
                <span className="flex flex-1 flex-col border-t border-slate-100 px-3 py-2.5">
                  <span className="text-sm font-semibold text-slate-900">{categoria.nombre}</span>
                  <span className="mt-0.5 line-clamp-2 text-xs text-slate-500">{categoria.descripcion}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* PRODUCTOS DESTACADOS */}
      <section aria-labelledby="titulo-destacados" className="mx-auto max-w-7xl px-4 pt-12 sm:px-6">
        <Encabezado
          id="titulo-destacados"
          titulo="Productos destacados"
          bajada="Una selección de nuestro catálogo."
          accion={<Link href="/productos" className="text-sm font-semibold text-[#243f8c] hover:underline">Ver todos</Link>}
        />
        <div className="mt-5">
          {loading ? (
            <p className="text-sm text-slate-500">Cargando productos…</p>
          ) : errorProductos ? (
            <div role="status" className="rounded-xl border border-slate-200 bg-white p-6 text-slate-700">
              <p className="font-semibold">El catálogo se está preparando.</p>
              <p className="mt-1 text-sm">Los productos van a aparecer cuando el servidor esté conectado.</p>
            </div>
          ) : productos.length === 0 ? (
            <p className="text-sm text-slate-500">Todavía no hay productos destacados.</p>
          ) : (
            <GrillaProductos>
              {productos.map((producto) => (
                <TarjetaProducto
                  key={producto._id || producto.codigo}
                  producto={producto}
                  onAgregar={agregar}
                  agregando={agregando === producto.codigo}
                  numeroWhatsApp={configuracion.whatsapp_numero}
                />
              ))}
            </GrillaProductos>
          )}
        </div>
      </section>

      <FranjaTandil />
      <SeccionMarcas />
      <SeccionVideos />

      <Aviso aviso={aviso} onCerrar={cerrarAviso} />
    </main>
  );
}

function Punto() {
  return <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[#62c2df]" />;
}
