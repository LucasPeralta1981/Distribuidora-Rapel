"use client";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CATEGORIAS } from "../lib/categorias";
import { useConfiguracionPublica } from "../lib/configuracion";
import { enlaceWhatsAppA } from "../lib/tienda.mjs";

function numeroLegible(digitos) {
  const m = String(digitos).match(/^54(9)?(\d{3})(\d{3})(\d{4})$/);
  return m ? `+54 ${m[1] ? "9 " : ""}${m[2]} ${m[3]}-${m[4]}` : `+${digitos}`;
}

export default function PiePagina() {
  const pathname = usePathname() || "";
  const configuracion = useConfiguracionPublica();
  if (pathname.startsWith("/admin")) return null;

  return (
    <footer className="no-imprimir mt-16 border-t border-slate-200 bg-white">
      <div className="mx-auto grid max-w-7xl gap-8 px-4 py-10 text-sm sm:px-6 md:grid-cols-[1.3fr_1fr_1fr]">
        <div>
          <div className="flex items-center gap-2.5">
            <Image src="/rapel-isotipo.webp" alt="" width={36} height={36} className="h-9 w-auto" />
            <span className="font-[family-name:var(--font-display)] text-lg font-extrabold tracking-[0.12em] text-[#243f8c]">R.A.P.E.L</span>
          </div>
          <p className="mt-3 max-w-sm text-slate-600">
            Repuestos, accesorios y herramientas. Herramientas EMTOP, lubricantes, neumáticos y más.
          </p>
          <p className="mt-2 text-slate-500">Tandil, Buenos Aires, Argentina</p>
        </div>
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Categorías</h2>
          <ul className="mt-3 space-y-1.5">
            {CATEGORIAS.map((categoria) => (
              <li key={categoria.nombre}>
                <Link href={`/productos?categoria=${encodeURIComponent(categoria.nombre)}`} className="text-slate-700 hover:text-[#243f8c]">
                  {categoria.nombre}
                </Link>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Atención</h2>
          <ul className="mt-3 space-y-1.5">
            <li>
              <a href={enlaceWhatsAppA(configuracion.whatsapp_numero, configuracion.whatsapp_mensaje)} target="_blank" rel="noopener noreferrer" className="text-slate-700 hover:text-[#243f8c]">
                WhatsApp {numeroLegible(configuracion.whatsapp_numero)}
              </a>
            </li>
            <li><Link href="/pedidos" className="text-slate-700 hover:text-[#243f8c]">Mis pedidos</Link></li>
            <li><Link href="/login" className="text-slate-700 hover:text-[#243f8c]">Ingresar a mi cuenta</Link></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-slate-100 py-4 text-center text-xs text-slate-400">
        © {new Date().getFullYear()} R.A.P.E.L · Todos los precios están expresados en pesos argentinos.
      </div>
    </footer>
  );
}
