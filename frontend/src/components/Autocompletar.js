"use client";
import { useEffect, useId, useRef, useState } from "react";
import { ESPERA_MS, MINIMO_CARACTERES, siguienteIndice } from "../lib/autocompletar.mjs";

// Campo de texto con sugerencias en vivo (combobox accesible).
// - Busca con espera (250 ms), desde 2 caracteres, y cancela pedidos viejos.
// - ↑ ↓ para moverse, Enter elige, Esc cierra; clic o toque también eligen.
// - `buscar(texto, signal)` devuelve la lista; `renderItem(item, activo)` la dibuja.
export default function Autocompletar({
  id,
  valor,
  alCambiar,
  buscar,
  alElegir,
  renderItem,
  claveItem = (item, i) => item?._id || item?.codigo || item?.email || i,
  textoAlElegir,
  limpiarAlElegir = false,
  alEnter,
  placeholder = "",
  className = "campo w-full",
  claseLista = "",
  minimo = MINIMO_CARACTERES,
  espera = ESPERA_MS,
  textoVacio = "Sin coincidencias",
  pie = null,
  deshabilitado = false,
  inputProps = {},
  "aria-label": ariaLabel,
}) {
  const generado = useId();
  const idCampo = id || `autocompletar-${generado}`;
  const idLista = `${idCampo}-lista`;
  const controlado = valor !== undefined;
  const [interno, setInterno] = useState("");
  const texto = controlado ? String(valor ?? "") : interno;

  const [resultado, setResultado] = useState({ termino: "", items: [], error: false });
  const [cargando, setCargando] = useState(false);
  const [abierto, setAbierto] = useState(false);
  const [activo, setActivo] = useState(-1);
  const escritoRef = useRef(false);
  const listaRef = useRef(null);
  const buscarRef = useRef(buscar);
  useEffect(() => {
    buscarRef.current = buscar;
  }, [buscar]);

  const termino = texto.trim();
  const suficiente = termino.length >= minimo;

  useEffect(() => {
    if (!escritoRef.current || !suficiente) return undefined;
    const control = new AbortController();
    const reloj = window.setTimeout(async () => {
      setCargando(true);
      try {
        const items = await buscarRef.current(termino, control.signal);
        if (!control.signal.aborted) {
          setResultado({ termino, items: Array.isArray(items) ? items : [], error: false });
          setActivo(-1);
        }
      } catch (error) {
        if (!control.signal.aborted && error?.name !== "AbortError") setResultado({ termino, items: [], error: true });
      } finally {
        if (!control.signal.aborted) setCargando(false);
      }
    }, espera);
    return () => {
      control.abort();
      window.clearTimeout(reloj);
    };
  }, [termino, suficiente, espera]);

  const vigente = suficiente && resultado.termino === termino;
  const items = vigente ? resultado.items : [];
  const mostrar = abierto && suficiente && (items.length > 0 || (vigente && !cargando) || cargando);

  useEffect(() => {
    if (activo < 0 || !listaRef.current) return;
    listaRef.current.querySelector(`[data-indice="${activo}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [activo]);

  function cambiarTexto(nuevo) {
    escritoRef.current = true;
    if (!controlado) setInterno(nuevo);
    alCambiar?.(nuevo);
    setAbierto(true);
    setActivo(-1);
  }

  function elegir(item) {
    escritoRef.current = false;
    const siguiente = limpiarAlElegir ? "" : textoAlElegir ? textoAlElegir(item) : texto;
    if (!controlado) setInterno(siguiente);
    if (siguiente !== texto) alCambiar?.(siguiente);
    setAbierto(false);
    setActivo(-1);
    alElegir?.(item);
  }

  function teclado(evento) {
    if (evento.key === "ArrowDown" || evento.key === "ArrowUp") {
      if (!suficiente) return;
      evento.preventDefault();
      if (!abierto) {
        setAbierto(true);
        return;
      }
      setActivo((a) => siguienteIndice(a, evento.key === "ArrowDown" ? 1 : -1, items.length));
    } else if (evento.key === "Enter") {
      if (mostrar && activo >= 0 && items[activo]) {
        evento.preventDefault();
        elegir(items[activo]);
      } else if (alEnter) {
        evento.preventDefault();
        setAbierto(false);
        alEnter(termino);
      } else if (mostrar && items.length === 1) {
        // Un solo resultado (p. ej. código exacto): Enter lo elige.
        evento.preventDefault();
        elegir(items[0]);
      } else if (mostrar) {
        evento.preventDefault();
      }
    } else if (evento.key === "Escape") {
      if (abierto) {
        evento.preventDefault();
        evento.stopPropagation();
        setAbierto(false);
        setActivo(-1);
      }
    } else if (evento.key === "Tab") {
      setAbierto(false);
    }
  }

  const idActivo = mostrar && activo >= 0 ? `${idCampo}-op-${activo}` : undefined;

  return (
    <div className="relative">
      <input
        {...inputProps}
        id={idCampo}
        type={inputProps.type || "text"}
        value={texto}
        onChange={(e) => cambiarTexto(e.target.value)}
        onKeyDown={teclado}
        onFocus={(e) => {
          if (suficiente && resultado.termino === termino && resultado.items.length) setAbierto(true);
          inputProps.onFocus?.(e);
        }}
        onBlur={(e) => {
          setAbierto(false);
          inputProps.onBlur?.(e);
        }}
        placeholder={placeholder}
        disabled={deshabilitado}
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        role="combobox"
        aria-label={ariaLabel}
        aria-autocomplete="list"
        aria-expanded={mostrar}
        aria-controls={idLista}
        aria-activedescendant={idActivo}
        className={className}
      />
      {mostrar && (
        <div
          ref={listaRef}
          className={`absolute left-0 right-0 z-50 mt-1 max-h-[min(24rem,60vh)] overflow-y-auto overscroll-contain rounded-lg border border-slate-200 bg-white text-left shadow-lg ${claseLista}`}
          // Que tocar la lista no le quite el foco al campo (si no, se cierra antes del clic).
          onPointerDown={(e) => e.preventDefault()}
          onMouseDown={(e) => e.preventDefault()}
        >
          <ul id={idLista} role="listbox" aria-label="Sugerencias" className="divide-y divide-slate-100">
            {items.map((item, i) => (
              <li
                key={claveItem(item, i)}
                id={`${idCampo}-op-${i}`}
                data-indice={i}
                role="option"
                aria-selected={i === activo}
                onClick={() => elegir(item)}
                onMouseEnter={() => setActivo(i)}
                className={`cursor-pointer px-3 py-2 text-sm ${i === activo ? "bg-[#eaf0fb]" : "hover:bg-slate-50"}`}
              >
                {renderItem ? renderItem(item, i === activo) : String(item)}
              </li>
            ))}
          </ul>
          {items.length === 0 && (
            <p className="px-3 py-2 text-sm text-slate-500" role="status">
              {cargando ? "Buscando…" : resultado.error && vigente ? "No se pudo buscar. Revisá la conexión." : textoVacio}
            </p>
          )}
          {items.length > 0 && cargando && <p className="px-3 py-1 text-[11px] text-slate-400" role="status">Actualizando…</p>}
          {pie && items.length > 0 && <div className="border-t border-slate-100">{typeof pie === "function" ? pie(termino) : pie}</div>}
        </div>
      )}
    </div>
  );
}
