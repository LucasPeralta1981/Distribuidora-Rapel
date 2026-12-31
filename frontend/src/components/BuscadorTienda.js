"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import Autocompletar from "./Autocompletar";
import ImagenProducto from "../lib/ImagenProducto";
import { API_URL, getCurrentUser } from "../lib/api";
import { codigoVisible, marcaVisible } from "../lib/catalogo.mjs";
import { entregaInmediata } from "../lib/entregas.mjs";
import { disponibilidadCorta, itemsDeRespuesta, ordenarProductos, precioTienda, rutaSugerenciasTienda } from "../lib/autocompletar.mjs";
import { formatearPrecio } from "../lib/tienda.mjs";
import { IconoLupa } from "./Iconos";
import PrecioSoloAdmin from "./PrecioSoloAdmin";

const SUGERENCIAS_TIENDA = 6;

// Usa el listado público ya publicado (GET /productos/listado). Con sesión se
// manda el token para que un cliente mayorista vea su precio.
async function buscarEnTienda(texto, signal) {
  const ruta = rutaSugerenciasTienda(texto, SUGERENCIAS_TIENDA);
  if (!ruta) return [];
  const headers = {};
  const usuario = getCurrentUser();
  if (usuario?.token) headers.Authorization = `Bearer ${usuario.token}`;
  const respuesta = await fetch(`${API_URL}${ruta}`, { headers, signal });
  if (!respuesta.ok) throw new Error("No se pudo buscar.");
  return ordenarProductos(itemsDeRespuesta(await respuesta.json()), texto, SUGERENCIAS_TIENDA);
}

function SugerenciaTienda({ producto }) {
  const precio = precioTienda(producto);
  const disp = disponibilidadCorta(producto);
  const marca = marcaVisible(producto);
  return (
    <div className="flex items-center gap-3">
      <span className="relative h-12 w-12 shrink-0 overflow-hidden rounded-md border border-slate-100 bg-white">
        <ImagenProducto src={producto.imagen} alt={producto.nombre} categoria={producto.categoria} sizes="48px" padding="p-1" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[14px] font-medium text-slate-800">{producto.nombre}</span>
        <span className="mt-0.5 block truncate text-[11px] text-slate-500">
          {marca && <span className="mr-1.5 font-semibold uppercase">{marca}</span>}
          Cód. <span className="font-mono">{codigoVisible(producto) || "s/d"}</span>
        </span>
      </span>
      <span className="shrink-0 text-right">
        {precio.tipo === "consulta" ? (
          <>
            <span className="block text-[13px] font-semibold text-[#243f8c]">Consultar</span>
            <PrecioSoloAdmin producto={producto} variante="sugerencia" />
          </>
        ) : (
          <span className="block text-[14px] font-bold text-slate-900">{formatearPrecio(precio.valor)}</span>
        )}
        {precio.tipo !== "consulta" && entregaInmediata(producto) && <span className="block text-[10px] font-semibold text-emerald-700">Entrega inmediata</span>}
        {disp.tipo === "sin" && precio.tipo !== "consulta" && <span className="block text-[10px] text-slate-400">Sin stock</span>}
        {precio.mayorista && <span className="block text-[10px] font-semibold uppercase text-[#243f8c]">Mayorista</span>}
      </span>
    </div>
  );
}

// Buscador del encabezado: sugerencias en vivo, Enter va a los resultados y
// tocar una sugerencia abre la ficha del producto.
export default function BuscadorTienda({ inicial = "" }) {
  const router = useRouter();
  const [texto, setTexto] = useState(inicial);

  function irAResultados(termino) {
    const t = String(termino ?? texto).trim();
    router.push(t ? `/productos?buscar=${encodeURIComponent(t)}` : "/productos");
  }

  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        irAResultados(texto);
      }}
      className="col-span-2 md:order-2 md:col-span-1"
    >
      <label htmlFor="buscador-tienda" className="sr-only">Buscar productos por nombre, marca o código</label>
      <div className="group relative rounded-full border border-slate-200 bg-slate-50 shadow-[0_1px_2px_rgba(15,23,42,0.05)] transition focus-within:border-[#243f8c] focus-within:bg-white focus-within:shadow-[0_0_0_3px_rgba(40,73,154,0.12)]">
        <IconoLupa className="pointer-events-none absolute left-3.5 top-1/2 z-10 h-[18px] w-[18px] -translate-y-1/2 text-slate-400 group-focus-within:text-[#243f8c]" />
        <Autocompletar
          id="buscador-tienda"
          valor={texto}
          alCambiar={setTexto}
          buscar={buscarEnTienda}
          alElegir={(p) => router.push(`/productos/${encodeURIComponent(p.codigo)}`)}
          limpiarAlElegir
          alEnter={irAResultados}
          renderItem={(p) => <SugerenciaTienda producto={p} />}
          placeholder="Buscá por producto, marca o código"
          textoVacio="No encontramos productos con ese texto"
          claseLista="rounded-xl"
          inputProps={{ type: "search", name: "buscar", enterKeyHint: "search" }}
          className="h-10 w-full min-w-0 rounded-full bg-transparent pl-10 pr-24 text-[15px] text-slate-800 placeholder:text-slate-400 focus:outline-none [&::-webkit-search-cancel-button]:hidden"
          pie={(termino) => (
            <Link
              href={`/productos?buscar=${encodeURIComponent(termino)}`}
              className="block px-3 py-2 text-center text-[13px] font-semibold text-[#243f8c] hover:bg-slate-50"
            >
              Ver todos los resultados para “{termino}”
            </Link>
          )}
        />
        <button type="submit" className="btn btn-primario btn-sm absolute right-1 top-1/2 z-10 -translate-y-1/2 rounded-full px-4">
          Buscar
        </button>
      </div>
    </form>
  );
}
