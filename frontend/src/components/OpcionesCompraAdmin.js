"use client";
import { useState } from "react";
import { BuscadorProducto } from "./BuscadoresAdmin";
import {
  MAXIMO_ITEMS,
  MAXIMO_OPCIONES,
  agregarItemAOpcion,
  cuerpoOpciones,
  leerPrecio,
  opcionVacia,
  opcionesDesdeServidor,
  validarOpciones,
} from "../lib/combos.mjs";
import { formatearPrecio } from "../lib/tienda.mjs";

const campo = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";

// "Opciones de compra" de una oferta del inicio: cada opción es un precio final
// para uno o varios productos (p. ej. "Sólo la grasa", "Combo 1: grasa + pistola").
// En la tienda aparece un botón "Comprar · $..." por opción debajo de la placa.
export default function OpcionesCompraAdmin({ oferta, solicitud, alGuardar, deshabilitado = false }) {
  const [abierto, setAbierto] = useState(false);
  const [opciones, setOpciones] = useState(() => opcionesDesdeServidor(oferta.opciones));
  const [cambiado, setCambiado] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [mensaje, setMensaje] = useState(null);
  const guardadas = Array.isArray(oferta.opciones) ? oferta.opciones : [];

  const cambiar = (indice, cambios) => {
    setOpciones((previas) => previas.map((o, i) => (i === indice ? { ...o, ...cambios } : o)));
    setCambiado(true);
    setMensaje(null);
  };

  const cambiarItem = (indice, codigo, cantidad) => {
    setOpciones((previas) => previas.map((o, i) => (i === indice
      ? { ...o, items: o.items.map((item) => (item.codigo === codigo ? { ...item, cantidad } : item)) }
      : o)));
    setCambiado(true);
  };

  const quitarItem = (indice, codigo) => {
    setOpciones((previas) => previas.map((o, i) => (i === indice
      ? { ...o, items: o.items.filter((item) => item.codigo !== codigo) }
      : o)));
    setCambiado(true);
  };

  const agregarProducto = (indice, producto) => {
    setOpciones((previas) => previas.map((o, i) => (i === indice ? agregarItemAOpcion(o, producto) : o)));
    setCambiado(true);
    setMensaje(null);
  };

  const agregarOpcion = () => {
    setOpciones((previas) => [...previas, { ...opcionVacia(), hasta: oferta.hasta || "" }]);
    setCambiado(true);
  };

  const quitarOpcion = (indice) => {
    setOpciones((previas) => previas.filter((_, i) => i !== indice));
    setCambiado(true);
  };

  const mover = (indice, direccion) => {
    const destino = indice + direccion;
    if (destino < 0 || destino >= opciones.length) return;
    setOpciones((previas) => {
      const copia = [...previas];
      [copia[indice], copia[destino]] = [copia[destino], copia[indice]];
      return copia;
    });
    setCambiado(true);
  };

  const descartar = () => {
    setOpciones(opcionesDesdeServidor(oferta.opciones));
    setCambiado(false);
    setMensaje(null);
  };

  const guardar = async () => {
    const error = validarOpciones(opciones);
    if (error) {
      setMensaje({ tipo: "error", texto: error });
      return;
    }
    setGuardando(true);
    setMensaje(null);
    try {
      const datos = await solicitud(`/ofertas/${oferta.id}/opciones`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cuerpoOpciones(opciones)),
      });
      const nuevas = datos?.oferta?.opciones || [];
      setOpciones(opcionesDesdeServidor(nuevas));
      setCambiado(false);
      setMensaje({ tipo: "exito", texto: "Opciones de compra guardadas." });
      alGuardar?.(nuevas);
    } catch (err) {
      setMensaje({
        tipo: "error",
        texto: err.status === 404 || err.status === 405
          ? "El servidor todavía no tiene las opciones de compra. Hay que actualizar el backend."
          : err.message,
      });
    } finally {
      setGuardando(false);
    }
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50">
      <button
        type="button"
        onClick={() => setAbierto((a) => !a)}
        aria-expanded={abierto}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm font-semibold text-slate-800"
      >
        <span>
          Opciones de compra{" "}
          <span className="font-normal text-slate-500">
            {guardadas.length
              ? `(${guardadas.length}: ${guardadas.map((o) => formatearPrecio(o.precio)).join(" · ")})`
              : "(sin botón de compra)"}
          </span>
        </span>
        <span aria-hidden="true">{abierto ? "▲" : "▼"}</span>
      </button>

      {abierto && (
        <div className="grid gap-3 border-t border-slate-200 p-3">
          <p className="text-xs text-slate-600">
            Cada opción es un botón <strong>“Comprar · $precio”</strong> debajo de la placa, y entra al carrito como una sola
            línea con sus productos al precio final que pongas. Sirve también con productos <em>sólo consulta</em> (aceites,
            grasas): sueltos siguen sin venderse. El precio de transferencia no se carga acá: si lo querés mostrar,
            ponelo en la placa.
          </p>

          {mensaje && (
            <p role={mensaje.tipo === "error" ? "alert" : "status"} className={`rounded-lg p-2 text-sm ${mensaje.tipo === "error" ? "bg-red-100 text-red-800" : "bg-green-100 text-green-800"}`}>
              {mensaje.texto}
            </p>
          )}

          {opciones.map((opcion, indice) => {
            const precio = leerPrecio(opcion.precio);
            const vencida = Boolean(guardadas.find((g) => g.id && g.id === opcion.id)?.vencida);
            return (
              <div key={opcion.id || `nueva-${indice}`} className="grid gap-3 rounded-lg border border-slate-200 bg-white p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-bold text-slate-500">
                    Opción {indice + 1}
                    {vencida && <span className="ml-2 rounded-full bg-red-100 px-2 py-0.5 text-red-800">Vencida</span>}
                  </span>
                  <div className="flex gap-1">
                    <button type="button" onClick={() => mover(indice, -1)} disabled={indice === 0} aria-label="Subir opción" className="rounded border border-slate-300 px-2 py-1 text-xs disabled:opacity-40">↑</button>
                    <button type="button" onClick={() => mover(indice, 1)} disabled={indice === opciones.length - 1} aria-label="Bajar opción" className="rounded border border-slate-300 px-2 py-1 text-xs disabled:opacity-40">↓</button>
                    <button type="button" onClick={() => quitarOpcion(indice)} className="rounded border border-red-200 px-2 py-1 text-xs font-semibold text-red-700 hover:bg-red-50">Quitar</button>
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-[1fr_160px_160px]">
                  <label className="text-xs font-semibold text-slate-600">Nombre
                    <input value={opcion.nombre} maxLength={80} onChange={(e) => cambiar(indice, { nombre: e.target.value })} placeholder="Combo 1: grasa + pistola" className={campo + " mt-1"} />
                  </label>
                  <label className="text-xs font-semibold text-slate-600">Precio final ($)
                    <input inputMode="decimal" value={opcion.precio} onChange={(e) => cambiar(indice, { precio: e.target.value })} placeholder="379.900" className={campo + " mt-1"} />
                    {Number.isFinite(precio) && precio > 0 && <span className="mt-0.5 block font-normal text-slate-500">{formatearPrecio(precio)}</span>}
                  </label>
                  <label className="text-xs font-semibold text-slate-600">Vigente hasta (opcional)
                    <input type="date" value={opcion.hasta} onChange={(e) => cambiar(indice, { hasta: e.target.value })} className={campo + " mt-1"} />
                  </label>
                </div>

                <div className="grid gap-2">
                  <span className="text-xs font-semibold text-slate-600">Productos</span>
                  {opcion.items.length === 0 && <p className="text-xs text-slate-500">Todavía no elegiste productos.</p>}
                  {opcion.items.map((item) => (
                    <div key={item.codigo} className="flex flex-wrap items-center gap-2 rounded border border-slate-100 bg-slate-50 px-2 py-1.5 text-sm">
                      <input
                        type="number"
                        min={1}
                        max={999}
                        value={item.cantidad}
                        onChange={(e) => cambiarItem(indice, item.codigo, e.target.value)}
                        aria-label={`Cantidad de ${item.codigo}`}
                        className="w-16 rounded border border-slate-300 px-2 py-1 text-sm"
                      />
                      <span className="min-w-0 flex-1">
                        <span className="font-mono text-xs text-slate-500">{item.codigo}</span>{" "}
                        {item.nombre || ""}
                        {!item.existe && <span className="ml-1 rounded bg-red-100 px-1 text-xs text-red-800">no está en el catálogo</span>}
                        {item.solo_consulta && <span className="ml-1 rounded bg-amber-100 px-1 text-xs text-amber-800">sólo consulta</span>}
                      </span>
                      <button type="button" onClick={() => quitarItem(indice, item.codigo)} aria-label={`Quitar ${item.codigo}`} className="text-xs font-semibold text-red-700 hover:underline">Quitar</button>
                    </div>
                  ))}
                  {opcion.items.length < MAXIMO_ITEMS && (
                    <BuscadorProducto
                      id={`producto-opcion-${oferta.id}-${indice}`}
                      alElegir={(producto) => agregarProducto(indice, producto)}
                      placeholder="Agregar producto: código, SKU, nombre o marca"
                      className={campo}
                    />
                  )}
                </div>
              </div>
            );
          })}

          <div className="flex flex-wrap gap-2">
            {opciones.length < MAXIMO_OPCIONES && (
              <button type="button" onClick={agregarOpcion} className="rounded-lg border border-[#243f8c] px-3 py-2 text-sm font-semibold text-[#243f8c] hover:bg-blue-50">
                + Agregar opción
              </button>
            )}
            {cambiado && (
              <>
                <button type="button" onClick={guardar} disabled={guardando || deshabilitado} className="rounded-lg bg-[#243f8c] px-3 py-2 text-sm font-semibold text-white hover:bg-[#1b3474] disabled:bg-gray-400">
                  {guardando ? "Guardando…" : "Guardar opciones"}
                </button>
                <button type="button" onClick={descartar} disabled={guardando} className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">
                  Descartar
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
