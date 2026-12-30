"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { API_URL } from "../lib/api";
import ImagenProducto from "../lib/ImagenProducto";

// El carrito guarda código, nombre y precio, pero no la foto: la pedimos una
// vez por código (caché en memoria) para mostrar la miniatura. Mientras carga
// o si no hay foto se ve la imagen genérica R.A.P.E.L del rubro.
const cache = new Map();

function datosProducto(codigo) {
  if (!cache.has(codigo)) {
    cache.set(
      codigo,
      fetch(`${API_URL}/productos/${encodeURIComponent(codigo)}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((p) => (p ? { imagen: p.imagen, categoria: p.categoria } : {}))
        .catch(() => ({}))
    );
  }
  return cache.get(codigo);
}

export default function MiniaturaCarrito({ codigo, nombre, imagen, categoria }) {
  const [datos, setDatos] = useState(imagen || categoria ? { imagen, categoria } : null);

  useEffect(() => {
    if (datos || !codigo) return undefined;
    let vivo = true;
    datosProducto(codigo).then((d) => vivo && setDatos(d));
    return () => {
      vivo = false;
    };
  }, [codigo, datos]);

  return (
    <Link
      href={`/productos/${encodeURIComponent(codigo)}`}
      className="relative block h-20 w-20 shrink-0 overflow-hidden rounded-lg border border-slate-100 bg-white"
      aria-label={`Ver ${nombre || "producto"}`}
    >
      <ImagenProducto
        key={datos?.imagen || "sin-foto"}
        src={datos?.imagen}
        alt={nombre}
        nombre={nombre}
        categoria={datos?.categoria}
        sizes="80px"
        padding="p-1.5"
      />
    </Link>
  );
}
