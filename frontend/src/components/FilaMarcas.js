"use client";

import Image from "next/image";
import { useEffect, useRef } from "react";
import { buscarMarca } from "../lib/marcas";
import { mismaMarca } from "../lib/filaMarcas.mjs";

// Una sola fila de marcas arriba del listado (Lubricantes, Neumáticos…).
// Tocar una marca filtra al instante; tocarla de nuevo o "Todas" la quita.
// En el celular la fila se desliza de costado y nunca ocupa más de una línea.
export default function FilaMarcas({ marcas, elegida, onElegir }) {
  const contenedor = useRef(null);

  // Si la marca elegida quedó fuera de la vista (celular), se la acerca sin mover la página.
  useEffect(() => {
    const caja = contenedor.current;
    const activo = caja?.querySelector('[aria-pressed="true"]');
    if (!caja || !activo) return;
    const izquierda = activo.offsetLeft - caja.offsetLeft;
    if (izquierda < caja.scrollLeft || izquierda + activo.offsetWidth > caja.scrollLeft + caja.clientWidth) {
      caja.scrollTo({ left: Math.max(0, izquierda - 16), behavior: "smooth" });
    }
  }, [elegida]);

  return (
    <div className="mb-4">
      <p id="titulo-fila-marcas" className="mb-1.5 text-sm font-semibold text-slate-700">Elegí la marca</p>
      <div
        ref={contenedor}
        role="group"
        aria-labelledby="titulo-fila-marcas"
        className="-mx-4 flex snap-x gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:px-0 [&::-webkit-scrollbar]:hidden"
      >
        <Chip activo={!elegida} onClick={() => onElegir("")}>
          <span className="text-base font-bold">Todas</span>
        </Chip>
        {marcas.map(({ valor, cantidad }) => {
          const activo = mismaMarca(valor, elegida);
          return (
            <Chip key={valor} activo={activo} onClick={() => onElegir(activo ? "" : valor)} etiqueta={`${valor}${cantidad ? `, ${cantidad} productos` : ""}`}>
              <Marca nombre={valor} />
              {cantidad > 0 && <span className="text-xs font-normal text-slate-400">{cantidad.toLocaleString("es-AR")}</span>}
            </Chip>
          );
        })}
      </div>
    </div>
  );
}

function Chip({ activo, onClick, etiqueta, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={activo}
      aria-label={etiqueta}
      className={`flex h-12 shrink-0 snap-start items-center gap-2 rounded-xl border px-4 transition ${
        activo
          ? "border-[#243f8c] bg-[#eaf0fb] text-[#243f8c] ring-2 ring-[#243f8c]/30"
          : "border-slate-200 bg-white text-slate-800 hover:border-[#243f8c]/50"
      }`}
    >
      {children}
    </button>
  );
}

// Logo si lo tenemos. Un logo que es sólo el símbolo (Shell) va con el nombre;
// uno que ya es el nombre escrito (Dunlop, Falken) va solo. Si no hay logo, el nombre.
function Marca({ nombre }) {
  const marca = buscarMarca(nombre);
  const texto = <span className="whitespace-nowrap text-base font-bold">{marca?.nombre || nombre}</span>;
  if (!marca?.logo) return texto;
  const esPalabra = marca.ancho / marca.alto > 2.5;
  const alto = esPalabra ? 20 : 26;
  return (
    <>
      <Image
        src={marca.logo}
        alt={esPalabra ? marca.nombre : ""}
        width={Math.round((marca.ancho / marca.alto) * alto)}
        height={alto}
        className="object-contain"
        style={{ height: alto, width: "auto", maxWidth: 110 }}
      />
      {!esPalabra && texto}
    </>
  );
}
