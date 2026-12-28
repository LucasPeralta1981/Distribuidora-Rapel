"use client";
import { useState } from "react";
import Image from "next/image";
import { IMAGEN_SIN_FOTO, srcImagenProducto } from "./imagenFallback.mjs";

// Imagen de producto única para toda la tienda y el panel. Si el producto no
// tiene foto (vacía, null, "string", URL inválida) o la foto no carga, muestra
// la imagen R.A.P.E.L "Imagen no disponible" (public/sin-imagen-rapel.webp).
export default function ImagenProducto({
  src,
  alt,
  sizes = "(max-width: 768px) 100vw, 33vw",
  className = "absolute inset-0",
  padding = "p-5",
}) {
  const original = srcImagenProducto(src);
  // Guardamos qué URL falló: si cambia el producto se vuelve a intentar sola.
  const [fallida, setFallida] = useState(null);
  const sinFoto = original === IMAGEN_SIN_FOTO || fallida === original;
  const actual = sinFoto ? IMAGEN_SIN_FOTO : original;

  return (
    <Image
      key={actual}
      src={actual}
      alt={sinFoto ? `${alt || "Producto R.A.P.E.L"} (imagen no disponible)` : alt || "Producto R.A.P.E.L"}
      fill
      unoptimized
      sizes={sizes}
      className={`object-contain ${sinFoto ? "p-0" : padding} ${className}`}
      // Sin bucle: si falla la de reemplazo no se vuelve a cambiar nada.
      onError={sinFoto ? undefined : () => setFallida(original)}
    />
  );
}
