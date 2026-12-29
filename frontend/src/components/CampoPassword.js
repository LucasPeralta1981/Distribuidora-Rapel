"use client";
import { useId, useState } from "react";
import { IconoOjo, IconoOjoTachado } from "./Iconos";

// Campo de contraseña con botón "ojito" para mostrar u ocultar lo escrito.
// Acepta las mismas props que un <input>; el tipo lo maneja el componente.
export default function CampoPassword({ id, className = "", contenedorClassName = "", ...props }) {
  const idGenerado = useId();
  const idCampo = id || idGenerado;
  const [visible, setVisible] = useState(false);
  const etiqueta = visible ? "Ocultar contraseña" : "Mostrar contraseña";

  return (
    <div className={`relative ${contenedorClassName}`}>
      <input
        {...props}
        id={idCampo}
        type={visible ? "text" : "password"}
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        className={`${className} pr-12`}
      />
      <button
        type="button"
        onClick={() => setVisible((actual) => !actual)}
        // Evita que el campo pierda el foco (y que se cierre el teclado en el celular).
        onMouseDown={(e) => e.preventDefault()}
        aria-label={etiqueta}
        title={etiqueta}
        aria-controls={idCampo}
        className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-lg text-slate-500 hover:text-slate-800 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[#243f8c]"
      >
        {visible ? <IconoOjoTachado /> : <IconoOjo />}
      </button>
    </div>
  );
}
