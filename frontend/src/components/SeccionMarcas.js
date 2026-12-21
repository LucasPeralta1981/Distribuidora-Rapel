import Link from "next/link";
import { MARCAS } from "../lib/marcas";
import LogoMarca from "./LogoMarca";

export default function SeccionMarcas() {
  return (
    <section aria-labelledby="titulo-marcas" className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <Encabezado id="titulo-marcas" titulo="Nuestras marcas" bajada="Trabajamos con marcas líderes en herramientas, lubricantes y neumáticos." />
      <ul className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-8">
        {MARCAS.map((marca) => (
          <li key={marca.nombre}>
            <Link
              href={`/productos?marca=${encodeURIComponent(marca.nombre)}`}
              className="flex h-24 flex-col items-center justify-center gap-2 rounded-xl border border-slate-200/80 bg-white px-3 transition hover:border-[#28499a]/40 hover:shadow-sm"
              aria-label={`Ver productos ${marca.nombre}`}
            >
              <span className="flex h-10 items-center">
                {marca.logo ? <LogoMarca nombre={marca.nombre} alto={marca.alto / marca.ancho > 0.5 ? 36 : 26} /> : (
                  <span className="font-[family-name:var(--font-display)] text-xl font-extrabold tracking-wide text-slate-800">{marca.nombre}</span>
                )}
              </span>
              <span className="text-[11px] text-slate-500">{marca.rubro}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Encabezado({ id, titulo, bajada, accion }) {
  return (
    <div className="flex items-end justify-between gap-4">
      <div>
        <h2 id={id} className="text-xl font-bold text-slate-900 sm:text-2xl">{titulo}</h2>
        {bajada && <p className="mt-1 text-sm text-slate-500">{bajada}</p>}
      </div>
      {accion}
    </div>
  );
}
