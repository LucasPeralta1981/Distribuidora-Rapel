"use client";
import Link from "next/link";
import ImagenProducto from "../lib/ImagenProducto";
import { codigoVisible, marcaVisible } from "../lib/catalogo.mjs";
import { disponible, esSoloConsulta } from "../lib/stock";
import { entregaInmediata } from "../lib/entregas.mjs";
import { enlaceWhatsAppA, formatearPrecio } from "../lib/tienda.mjs";
import { mensajeProducto } from "../lib/whatsapp";
import { IconoCarrito, IconoWhatsApp } from "./Iconos";
import PrecioSoloAdmin from "./PrecioSoloAdmin";

// Tarjeta compacta: imagen cuadrada protagonista, datos y botones siempre al
// fondo (flex column + mt-auto) para que todas las tarjetas queden parejas.
export default function TarjetaProducto({ producto, onAgregar, agregando = false, numeroWhatsApp }) {
  const enlace = `/productos/${encodeURIComponent(producto.codigo)}`;
  const consulta = esSoloConsulta(producto) || producto.precio == null;
  const vendible = !consulta && disponible(producto);
  const marca = marcaVisible(producto);
  const codigo = codigoVisible(producto);

  return (
    <article className="@container group flex h-full flex-col overflow-hidden rounded-xl border border-slate-200/80 bg-white transition hover:border-slate-300 hover:shadow-[0_6px_18px_rgba(15,23,42,0.08)]">
      <Link href={enlace} className="relative block aspect-square bg-white" tabIndex={-1} aria-hidden="true">
        <ImagenProducto
          src={producto.imagen}
          alt={producto.nombre}
          categoria={producto.categoria}
          sizes="(max-width: 640px) 50vw, (max-width: 1024px) 33vw, 20vw"
          padding="p-3"
          className="absolute inset-0 transition duration-300 group-hover:scale-[1.03]"
        />
        {consulta ? (
          <span className="absolute left-2 top-2 rounded-full bg-slate-100/95 px-2 py-0.5 text-[10px] font-semibold text-slate-600">Consulta</span>
        ) : entregaInmediata(producto) ? (
          <span className="absolute left-2 top-2 rounded-full bg-emerald-50/95 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">Entrega inmediata</span>
        ) : null}
      </Link>

      <div className="flex flex-1 flex-col border-t border-slate-100 p-3">
        <p className="h-4 truncate text-[11px] font-semibold uppercase tracking-wide text-slate-500">{marca}</p>
        <h3 className="mt-0.5 line-clamp-2 min-h-[2.5rem] text-[13.5px] font-medium leading-5 text-slate-800">
          <Link href={enlace} className="hover:text-[#243f8c]">{producto.nombre}</Link>
        </h3>
        <p className="mt-1 truncate text-[11px] text-slate-400">
          Cód. <span className="font-mono text-slate-500">{codigo || "s/d"}</span>
        </p>

        <div className="mt-auto pt-2">
          {consulta ? (
            <>
              <p className="text-sm font-semibold text-[#243f8c]">Consultar precio</p>
              <PrecioSoloAdmin producto={producto} />
            </>
          ) : (
            <>
              {producto.precio_tipo === "MAYORISTA" && <p className="text-[10px] font-semibold uppercase text-[#243f8c]">Precio mayorista</p>}
              <p className="text-lg font-bold leading-6 text-slate-900">{formatearPrecio(producto.precio)}</p>
            </>
          )}

          <div className="mt-2 grid grid-cols-[auto_1fr] gap-1.5">
            <Link href={enlace} className="btn btn-secundario btn-sm px-2.5">Ver</Link>
            {consulta ? (
              <a
                href={enlaceWhatsAppA(numeroWhatsApp, mensajeProducto(producto))}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-whatsapp btn-sm px-2"
                data-producto={producto.codigo}
                aria-label={`Consultar por WhatsApp: ${producto.nombre}`}
              >
                <IconoWhatsApp className="h-4 w-4" /> Consultar
              </a>
            ) : (
              <button
                type="button"
                onClick={() => onAgregar?.(producto)}
                disabled={!vendible || agregando}
                className="btn btn-primario btn-sm px-2"
                aria-label={vendible ? `Agregar al carrito: ${producto.nombre}` : undefined}
              >
                {!vendible ? "Sin stock" : agregando ? "Agregando…" : (
                  <>
                    <IconoCarrito className="h-4 w-4 shrink-0" />
                    <span className="@[12.5rem]:hidden">Agregar</span>
                    <span className="hidden @[12.5rem]:inline">Agregar al carrito</span>
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      </div>
    </article>
  );
}

export function GrillaProductos({ children }) {
  return (
    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-3 md:grid-cols-4 xl:grid-cols-5">
      {children}
    </div>
  );
}
