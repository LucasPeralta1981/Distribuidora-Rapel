"use client";
import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { ACTIVIDAD_HABILITADA, registrarActividad } from "../lib/actividad";
import { codigoDeRutaProducto, rutaRegistrable } from "../lib/etapa1.mjs";

// Registra visitas, fichas de producto y clics a WhatsApp. No dibuja nada.
export default function RegistroActividad() {
  const pathname = usePathname() || "";

  useEffect(() => {
    if (!ACTIVIDAD_HABILITADA || !rutaRegistrable(pathname)) return;
    registrarActividad("visita", { ruta: pathname });
    const codigo = codigoDeRutaProducto(pathname);
    if (codigo) registrarActividad("vista_producto", { ruta: pathname, producto: codigo });
  }, [pathname]);

  useEffect(() => {
    if (!ACTIVIDAD_HABILITADA) return undefined;
    function alHacerClick(evento) {
      const enlace = evento.target?.closest?.("a[href*='wa.me'], a[href*='api.whatsapp.com']");
      if (!enlace || !rutaRegistrable(window.location.pathname)) return;
      const producto = enlace.closest("[data-producto]")?.getAttribute("data-producto")
        || codigoDeRutaProducto(window.location.pathname);
      registrarActividad(producto ? "consulta" : "click_whatsapp", producto ? { producto } : {});
    }
    document.addEventListener("click", alHacerClick, true);
    return () => document.removeEventListener("click", alHacerClick, true);
  }, []);

  return null;
}
