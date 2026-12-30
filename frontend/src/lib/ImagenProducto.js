"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import ImagenGenerica from "./ImagenGenerica";
import {
  ESPERA_REINTENTO_MS,
  IMAGEN_SIN_FOTO,
  REINTENTOS_IMAGEN,
  imagenRota,
  referrerDeIntento,
  srcImagenProducto,
  urlConReintento,
} from "./imagenFallback.mjs";

// Imagen de producto única para toda la tienda y el panel.
// - Sin foto (vacía, null, "string", URL inválida): genérica R.A.P.E.L del rubro.
// - Con foto: <img> nativo (no next/image) para que el navegador la pida tal
//   cual. Si falla, se reintenta (salteando caché y luego con Referer) antes de
//   rendirse; sólo una foto realmente rota termina en la genérica.
// - Un error ocurrido antes de hidratar React (evento perdido) se detecta al
//   montar con complete/naturalWidth y entra al mismo circuito de reintentos.
function esChica(sizes) {
  const m = /^\s*(\d+)px\s*$/.exec(String(sizes || ""));
  return Boolean(m) && Number(m[1]) <= 96;
}

function FotoConReintentos({ original, alt, sizes, className, padding, categoria, nombre }) {
  const [intento, setIntento] = useState(0);
  const [fallida, setFallida] = useState(false);
  const imgRef = useRef(null);
  const temporizador = useRef(null);

  const intentoRef = useRef(0);

  // Sin efectos dentro de updaters de estado (StrictMode los ejecuta dos veces).
  const fallo = useCallback(() => {
    if (temporizador.current) return; // ya hay un reintento en camino
    const actual = intentoRef.current;
    if (actual >= REINTENTOS_IMAGEN) {
      setFallida(true);
      return;
    }
    const siguiente = actual + 1;
    temporizador.current = setTimeout(() => {
      temporizador.current = null;
      intentoRef.current = siguiente;
      setIntento(siguiente);
    }, ESPERA_REINTENTO_MS[siguiente] ?? 1500);
  }, []);

  useEffect(() => () => clearTimeout(temporizador.current), []);

  // Error ocurrido antes de hidratar: el evento se perdió, lo detectamos acá.
  useEffect(() => {
    if (imagenRota(imgRef.current)) fallo();
  }, [fallo]);

  // Si después de un corte vuelve la conexión, probamos de nuevo desde cero.
  useEffect(() => {
    if (!fallida) return undefined;
    const reintentar = () => {
      intentoRef.current = 0;
      setFallida(false);
      setIntento(0);
    };
    window.addEventListener("online", reintentar);
    return () => window.removeEventListener("online", reintentar);
  }, [fallida]);

  if (fallida) {
    return <ImagenGenerica categoria={categoria} nombre={nombre || alt} compacta={esChica(sizes)} className={className} />;
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      ref={imgRef}
      key={intento}
      src={urlConReintento(original, intento)}
      alt={alt || "Producto R.A.P.E.L"}
      loading="lazy"
      decoding="async"
      referrerPolicy={referrerDeIntento(intento)}
      data-intento={intento}
      style={{ position: "absolute", inset: 0, width: "100%", height: "100%", color: "transparent" }}
      className={`object-contain ${padding} ${className}`}
      onLoad={(e) => {
        if (!(e.currentTarget.naturalWidth > 0)) fallo();
      }}
      onError={fallo}
    />
  );
}

export default function ImagenProducto({
  src,
  alt,
  categoria,
  nombre,
  sizes = "(max-width: 768px) 100vw, 33vw",
  className = "absolute inset-0",
  padding = "p-5",
}) {
  const original = srcImagenProducto(src);
  if (original === IMAGEN_SIN_FOTO) {
    return <ImagenGenerica categoria={categoria} nombre={nombre || alt} compacta={esChica(sizes)} className={className} />;
  }
  // key: si cambia la foto del producto, los reintentos arrancan de cero.
  return (
    <FotoConReintentos
      key={original}
      original={original}
      alt={alt}
      sizes={sizes}
      className={className}
      padding={padding}
      categoria={categoria}
      nombre={nombre}
    />
  );
}
