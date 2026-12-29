"use client";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { banderaActiva } from "../lib/etapa1.mjs";

// La sección de actividad aparece solo si el registro está activado.
const ACTIVIDAD = banderaActiva(process.env.NEXT_PUBLIC_REGISTRO_ACTIVIDAD);

const SECCIONES = [
  ["/admin/dashboard", "Resumen"],
  ["/admin/productos", "Productos y precios"],
  ["/admin/pedidos", "Pedidos"],
  ["/admin/clientes", "Clientes"],
  ["/admin/cuentas-corrientes", "Cuentas corrientes"],
  ["/admin/gastos", "Gastos"],
  ["/admin/presupuestos", "Presupuestos"],
  ["/admin/cargar-producto", "Cargar o importar"],
  ["/admin/ofertas", "Ofertas del inicio"],
  ["/admin/proveedores", "Proveedores"],
  ["/admin/comparador", "Comparador"],
  ["/admin/seriales", "Seriales"],
  ["/admin/descuentos", "Descuentos"],
  ["/admin/gestion", "Gestión"],
  ["/admin/pagos", "Pagos y seguridad"],
  ["/admin/auditoria", "Auditoría"],
  ["/admin/configuracion", "WhatsApp y videos"],
  ...(ACTIVIDAD ? [["/admin/actividad", "Actividad"]] : []),
];

export default function AdminNav() {
  const pathname = usePathname() || "";
  return (
    <header className="no-imprimir border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 sm:px-6">
        <Link href="/admin/dashboard" className="flex items-center gap-2">
          <Image src="/rapel-isotipo.webp" alt="" width={28} height={28} className="h-7 w-auto" />
          <span className="font-[family-name:var(--font-display)] text-sm font-extrabold tracking-[0.12em] text-[#243f8c]">R.A.P.E.L</span>
          <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800">ADMIN</span>
        </Link>
        <nav aria-label="Secciones del panel" className="-mx-1 flex flex-1 gap-1 overflow-x-auto text-[13px] [scrollbar-width:none] lg:flex-wrap lg:overflow-visible">
          {SECCIONES.map(([href, texto]) => {
            const activo = pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={activo ? "page" : undefined}
                className={`shrink-0 rounded-md px-2.5 py-1.5 font-medium ${activo ? "bg-[#eaf0fb] text-[#243f8c]" : "text-slate-600 hover:bg-slate-100"}`}
              >
                {texto}
              </Link>
            );
          })}
        </nav>
        <Link href="/" className="btn btn-fantasma btn-sm">Ver tienda</Link>
      </div>
    </header>
  );
}
