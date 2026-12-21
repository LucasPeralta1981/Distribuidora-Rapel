import Image from "next/image";
import { buscarMarca } from "../lib/marcas";

// Logo de la marca si lo tenemos; si no, el nombre en un chip prolijo.
export default function LogoMarca({ nombre, alto = 28, className = "" }) {
  const marca = buscarMarca(nombre);
  if (marca?.logo) {
    const ancho = Math.round((marca.ancho / marca.alto) * alto);
    return (
      <Image
        src={marca.logo}
        alt={`Logo de ${marca.nombre}`}
        width={ancho}
        height={alto}
        className={`h-auto max-w-full object-contain ${className}`}
        style={{ height: alto, width: "auto" }}
      />
    );
  }
  if (!nombre) return null;
  return (
    <span className={`inline-flex items-center rounded-md border border-slate-300 bg-white px-2.5 py-1 font-[family-name:var(--font-display)] text-sm font-extrabold uppercase tracking-wider text-slate-700 ${className}`}>
      {marca?.nombre || nombre}
    </span>
  );
}
