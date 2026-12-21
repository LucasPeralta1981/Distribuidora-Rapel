"use client";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { agregarProductoAlCarrito } from "./carrito";

// Lógica compartida de "Agregar al carrito" para listados y el inicio.
export function useAgregarAlCarrito() {
  const router = useRouter();
  const [agregando, setAgregando] = useState("");
  const [aviso, setAviso] = useState(null);

  const agregar = useCallback(async (producto) => {
    setAgregando(producto.codigo);
    setAviso(null);
    try {
      const ok = await agregarProductoAlCarrito(producto, 1);
      if (!ok) {
        router.push("/login");
        return;
      }
      setAviso({ tipo: "exito", texto: `${producto.nombre} se agregó al carrito.`, enlace: { href: "/carrito", texto: "Ver carrito" } });
    } catch (error) {
      setAviso({ tipo: "error", texto: error.message || "No se pudo agregar el producto." });
    } finally {
      setAgregando("");
    }
  }, [router]);

  const cerrarAviso = useCallback(() => setAviso(null), []);
  return { agregar, agregando, aviso, cerrarAviso };
}
