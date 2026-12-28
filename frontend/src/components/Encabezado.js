"use client";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { CATEGORIAS } from "../lib/categorias";
import { cerrarSesion, useSesion } from "../lib/sesion";
import { IconoCarrito, IconoLupa, IconoPedidos, IconoUsuario } from "./Iconos";
import { useUnidadesCarrito } from "../lib/contadorCarrito";
import { textoGlobito } from "../lib/sesionToken.mjs";

export default function Encabezado() {
  const pathname = usePathname() || "";
  if (pathname.startsWith("/admin")) return null;
  return (
    <Suspense fallback={<div className="h-[118px] border-b border-slate-200 bg-white" />}>
      <EncabezadoTienda pathname={pathname} />
    </Suspense>
  );
}

function EncabezadoTienda({ pathname }) {
  const usuario = useSesion();
  const esAdmin = String(usuario?.role || "").toUpperCase() === "ADMIN";
  const unidadesCarrito = useUnidadesCarrito(usuario?.email || "");
  const globito = textoGlobito(unidadesCarrito);
  const parametros = useSearchParams();
  const categoriaActual = pathname === "/productos" ? parametros.get("categoria") || "" : null;

  return (
    <header className="no-imprimir sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur supports-[backdrop-filter]:bg-white/85">
      <div className="hidden bg-[#28499a] text-[12px] text-white/90 sm:block">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-1.5">
          <p>Repuestos, accesorios y herramientas · Tandil, Buenos Aires</p>
          <p>Comprá online o consultanos por WhatsApp</p>
        </div>
      </div>

      <div className="mx-auto grid max-w-7xl grid-cols-[auto_1fr] items-center gap-x-4 gap-y-3 px-4 py-3 sm:px-6 md:grid-cols-[auto_minmax(0,1fr)_auto]">
        <Link href="/" className="flex items-center gap-2.5 rounded-md" aria-label="R.A.P.E.L, ir al inicio">
          <Image src="/rapel-isotipo.webp" alt="" width={40} height={42} priority className="h-10 w-auto" />
          <span className="leading-tight">
            <span className="block font-[family-name:var(--font-display)] text-lg font-extrabold tracking-[0.12em] text-[#28499a]">R.A.P.E.L</span>
            <span className="hidden text-[11px] text-slate-500 sm:block">Repuestos, accesorios y herramientas</span>
          </span>
        </Link>

        <nav aria-label="Cuenta" className="flex items-center justify-end gap-1 md:order-3">
          <Link href="/pedidos" className="hidden items-center gap-1.5 rounded-lg px-2.5 py-2 text-sm text-slate-600 hover:bg-slate-100 hover:text-slate-900 lg:flex">
            <IconoPedidos className="h-[18px] w-[18px]" /> Mis pedidos
          </Link>
          {usuario ? (
            <MenuUsuario usuario={usuario} esAdmin={esAdmin} />
          ) : (
            <Link href="/login" className="flex items-center gap-1.5 rounded-lg px-2.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">
              <IconoUsuario className="h-[18px] w-[18px]" />
              <span>Ingresar</span>
            </Link>
          )}
          <Link href="/carrito" className="relative flex items-center gap-1.5 rounded-lg px-2.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100" aria-label={globito ? `Ver carrito, ${unidadesCarrito} ${unidadesCarrito === 1 ? "artículo" : "artículos"}` : "Ver carrito"}>
            <span className="relative inline-flex">
              <IconoCarrito className="h-5 w-5" />
              {globito && (
                <span aria-hidden="true" className="absolute -right-2.5 -top-2 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[#e1251b] px-1 text-[11px] font-bold leading-none text-white ring-2 ring-white">
                  {globito}
                </span>
              )}
            </span>
            <span className="hidden sm:inline">Carrito</span>
          </Link>
        </nav>

        <Buscador key={pathname === "/productos" ? parametros.get("buscar") || "" : "inicio"} inicial={pathname === "/productos" ? parametros.get("buscar") || "" : ""} />
      </div>

      <nav aria-label="Categorías" className="border-t border-slate-100">
        <div className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-3 py-1.5 text-[13px] [scrollbar-width:none] sm:px-5 [&::-webkit-scrollbar]:hidden">
          <EnlaceCategoria href="/productos" activo={categoriaActual === ""}>Todos los productos</EnlaceCategoria>
          {CATEGORIAS.map((categoria) => (
            <EnlaceCategoria
              key={categoria.nombre}
              href={`/productos?categoria=${encodeURIComponent(categoria.nombre)}`}
              activo={categoriaActual === categoria.nombre}
            >
              {categoria.nombre}
            </EnlaceCategoria>
          ))}
        </div>
      </nav>
    </header>
  );
}

function EnlaceCategoria({ href, activo, children }) {
  return (
    <Link
      href={href}
      aria-current={activo ? "page" : undefined}
      className={`shrink-0 rounded-full px-3 py-1 font-medium transition ${activo ? "bg-[#eaf0fb] text-[#28499a]" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"}`}
    >
      {children}
    </Link>
  );
}

function Buscador({ inicial }) {
  const router = useRouter();
  const [texto, setTexto] = useState(inicial);

  function buscar(evento) {
    evento.preventDefault();
    const termino = texto.trim();
    router.push(termino ? `/productos?buscar=${encodeURIComponent(termino)}` : "/productos");
  }

  return (
    <form role="search" onSubmit={buscar} className="col-span-2 md:order-2 md:col-span-1">
      <label htmlFor="buscador-tienda" className="sr-only">Buscar productos por nombre, marca o código</label>
      <div className="group relative flex items-center rounded-full border border-slate-200 bg-slate-50 shadow-[0_1px_2px_rgba(15,23,42,0.05)] transition focus-within:border-[#28499a] focus-within:bg-white focus-within:shadow-[0_0_0_3px_rgba(40,73,154,0.12)]">
        <IconoLupa className="pointer-events-none absolute left-3.5 h-[18px] w-[18px] text-slate-400 group-focus-within:text-[#28499a]" />
        <input
          id="buscador-tienda"
          type="search"
          value={texto}
          onChange={(evento) => setTexto(evento.target.value)}
          placeholder="Buscá por producto, marca o código"
          autoComplete="off"
          className="h-10 w-full min-w-0 rounded-full bg-transparent pl-10 pr-24 text-[15px] text-slate-800 placeholder:text-slate-400 focus:outline-none [&::-webkit-search-cancel-button]:hidden"
        />
        <button type="submit" className="btn btn-primario btn-sm absolute right-1 rounded-full px-4">
          Buscar
        </button>
      </div>
    </form>
  );
}

function MenuUsuario({ usuario, esAdmin }) {
  const router = useRouter();
  const nombre = usuario.name || usuario.email.split("@")[0];
  return (
    <details className="relative">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded-lg px-2.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 [&::-webkit-details-marker]:hidden">
        <IconoUsuario className="h-[18px] w-[18px]" />
        <span className="hidden max-w-[9rem] truncate sm:inline">{nombre}</span>
        {esAdmin && <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800">ADMIN</span>}
      </summary>
      <div className="absolute right-0 z-50 mt-1 w-56 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 text-sm shadow-lg">
        <p className="truncate px-4 py-2 text-xs text-slate-500">{usuario.email}</p>
        <Link href="/pedidos" className="block px-4 py-2 text-slate-700 hover:bg-slate-50">Mis pedidos</Link>
        <Link href="/carrito" className="block px-4 py-2 text-slate-700 hover:bg-slate-50">Carrito</Link>
        {esAdmin && <Link href="/admin/dashboard" className="block px-4 py-2 font-medium text-[#28499a] hover:bg-slate-50">Panel de administración</Link>}
        <button
          type="button"
          onClick={() => {
            cerrarSesion();
            router.push("/");
          }}
          className="block w-full px-4 py-2 text-left text-red-700 hover:bg-red-50"
        >
          Cerrar sesión
        </button>
      </div>
    </details>
  );
}
