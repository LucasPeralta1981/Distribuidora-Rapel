"use client";
import { useState } from "react";
import Image from "next/image";
import ImagenGenerica from "./ImagenGenerica";
import { IMAGEN_SIN_FOTO, srcImagenProducto } from "./imagenFallback.mjs";

// Imagen de producto única para toda la tienda y el panel. Si el producto no
// tiene foto (vacía, null, "string", URL inválida) o la foto no carga (onError),
// muestra una imagen genérica R.A.P.E.L según el rubro (categoría y nombre).
// Las URLs con espacios (p. ej. de Impotools) se codifican antes de usarlas.
function esChica(sizes) {
  const m = /^\s*(\d+)px\s*$/.exec(String(sizes || ""));
  return Boolean(m) && Number(m[1]) <= 96;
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
  // Guardamos qué URL falló: si cambia el producto se vuelve a intentar sola.
  const [fallida, setFallida] = useState(null);
  const sinFoto = original === IMAGEN_SIN_FOTO || fallida === original;

  if (sinFoto) {
    return (
      <ImagenGenerica
        categoria={categoria}
        nombre={nombre || alt}
        compacta={esChica(sizes)}
        className={className}
      />
    );
  }

  return (
    <Image
      key={original}
      src={original}
      alt={alt || "Producto R.A.P.E.L"}
      fill
      unoptimized
      sizes={sizes}
      referrerPolicy="no-referrer"
      className={`object-contain ${padding} ${className}`}
      onError={() => setFallida(original)}
    />
  );
}
