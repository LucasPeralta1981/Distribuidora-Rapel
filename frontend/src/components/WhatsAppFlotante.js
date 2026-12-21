"use client";
import { usePathname } from "next/navigation";
import { useConfiguracionPublica } from "../lib/configuracion";
import { enlaceWhatsAppA } from "../lib/tienda.mjs";
import { IconoWhatsApp } from "./Iconos";

// Botón flotante verde: visible en todas las páginas públicas, con o sin sesión.
// El administrador lo activa o desactiva (y cambia número y mensaje) desde
// /admin/configuracion. Si el backend no tiene la ruta, queda activo por defecto.
export default function WhatsAppFlotante() {
  const pathname = usePathname() || "";
  const configuracion = useConfiguracionPublica();

  if (pathname.startsWith("/admin") || !configuracion.whatsapp_activo) return null;

  return (
    <a
      href={enlaceWhatsAppA(configuracion.whatsapp_numero, configuracion.whatsapp_mensaje)}
      target="_blank"
      rel="noopener noreferrer"
      aria-label="Escribinos por WhatsApp"
      title="Escribinos por WhatsApp"
      className="no-imprimir group fixed bottom-4 right-4 z-50 flex h-14 w-14 items-center justify-center rounded-full bg-[#25D366] text-white shadow-[0_6px_20px_rgba(37,211,102,0.45)] transition hover:scale-105 hover:bg-[#1ebe5b] focus-visible:outline-offset-4 sm:bottom-6 sm:right-6"
    >
      <IconoWhatsApp className="h-8 w-8" />
      <span className="pointer-events-none absolute right-16 hidden whitespace-nowrap rounded-md bg-slate-900 px-2.5 py-1 text-xs font-medium text-white opacity-0 shadow transition group-hover:opacity-100 sm:block">
        ¿Tenés una consulta?
      </span>
    </a>
  );
}
