"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { pedirListado } from "../../lib/listado";
import { ESTADO_VACIO, POR_PAGINA_TIENDA, agregarPagina, estadoDesdeUrl, hayFiltrosActivos, urlTienda } from "../../lib/paginacion.mjs";
import { useConfiguracionPublica } from "../../lib/configuracion";
import { useAgregarAlCarrito } from "../../lib/useAgregarAlCarrito";
import { registrarActividad } from "../../lib/actividad";
import Aviso from "../../components/Aviso";
import TarjetaProducto, { GrillaProductos } from "../../components/TarjetaProducto";
import FilaMarcas from "../../components/FilaMarcas";
import { marcasParaFila } from "../../lib/filaMarcas.mjs";

const ESPERA_BUSQUEDA = 400;

export default function ProductosPage() {
  return (
    <Suspense fallback={<main className="mx-auto max-w-7xl px-4 py-8 text-sm text-slate-500 sm:px-6">Cargando catálogo…</main>}>
      <CatalogoProductos />
    </Suspense>
  );
}

// Los filtros viven en la URL (/productos?categoria=...&marca=...&buscar=...):
// el enlace se puede compartir y el botón "atrás" funciona. Cada cambio pide
// al servidor sólo la primera página; el resto llega al bajar (scroll infinito).
function CatalogoProductos() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const clave = searchParams.toString();
  const estado = useMemo(() => estadoDesdeUrl(new URLSearchParams(clave)), [clave]);
  const [resultado, setResultado] = useState(null);
  const [facetas, setFacetas] = useState(null);
  const [error, setError] = useState({ clave: "", texto: "" });
  const [cargandoMas, setCargandoMas] = useState(false);
  const pidiendoMas = useRef(false);
  const { agregar, agregando, aviso, cerrarAviso } = useAgregarAlCarrito();
  const configuracion = useConfiguracionPublica();

  useEffect(() => {
    const controlador = new AbortController();
    pedirListado(estado, { pagina: 1, limite: POR_PAGINA_TIENDA }, controlador.signal)
      .then((datos) => {
        setResultado({ clave, ...datos });
        // Se recuerda de qué rubro son, para no mostrar marcas de otro mientras carga.
        if (datos.facetas) setFacetas({ ...datos.facetas, rubro: estado.categoria });
        setError({ clave, texto: "" });
      })
      .catch((err) => {
        if (err.name === "AbortError") return;
        console.error("Error cargando productos:", err);
        setError({ clave, texto: "No se pudieron cargar los productos. Probá de nuevo en unos minutos." });
      });
    return () => controlador.abort();
  }, [clave, estado]);

  const actual = resultado?.clave === clave ? resultado : null;
  const textoError = error.clave === clave ? error.texto : "";
  const cargando = !actual && !textoError;

  const navegar = useCallback(
    (cambios) => router.replace(urlTienda({ ...estado, ...cambios }), { scroll: false }),
    [estado, router]
  );

  const cargarMas = useCallback(async () => {
    if (!actual?.hayMas || pidiendoMas.current) return;
    pidiendoMas.current = true;
    setCargandoMas(true);
    try {
      const siguiente = await pedirListado(estado, { pagina: actual.pagina + 1, limite: POR_PAGINA_TIENDA, facetas: false });
      setResultado((previo) =>
        previo?.clave === clave
          ? { ...previo, items: agregarPagina(previo.items, siguiente.items), pagina: siguiente.pagina, hayMas: siguiente.hayMas, total: siguiente.total }
          : previo
      );
    } catch (err) {
      console.error("Error cargando más productos:", err);
    } finally {
      pidiendoMas.current = false;
      setCargandoMas(false);
    }
  }, [actual, clave, estado]);

  // Scroll infinito: al acercarse al final se pide la página siguiente.
  const centinela = useRef(null);
  useEffect(() => {
    const nodo = centinela.current;
    if (!nodo || typeof IntersectionObserver === "undefined") return undefined;
    const observador = new IntersectionObserver((entradas) => {
      if (entradas.some((e) => e.isIntersecting)) cargarMas();
    }, { rootMargin: "600px 0px" });
    observador.observe(nodo);
    return () => observador.disconnect();
  }, [cargarMas]);

  const { buscar, categoria, subcategoria, marca, orden, disponible } = estado;
  const hayFiltros = hayFiltrosActivos(estado);
  const titulo = buscar
    ? `Resultados para “${buscar}”`
    : [subcategoria || categoria, marca].filter(Boolean).join(" ") || "Todos los productos";
  const total = actual?.total ?? 0;
  // Mientras llega el filtro nuevo (p. ej. al tocar una marca) quedan a la vista
  // los productos anteriores, atenuados: la página no salta ni pierde la posición.
  const anteriores = cargando && resultado ? resultado.items : null;
  const items = actual?.items ?? anteriores ?? [];
  const categorias = facetas?.categorias ?? [];
  const marcas = facetas?.marcas ?? [];
  const subcategorias = facetas?.subcategorias ?? [];
  // En Lubricantes, Neumáticos, etc. la marca se elige en la fila de arriba;
  // entonces el filtro de marca de la barra lateral no se repite.
  const filaMarcas = facetas?.rubro === categoria ? marcasParaFila(categoria, marcas, marca) : null;
  const elegirMarca = useCallback((valor) => navegar({ marca: valor }), [navegar]);

  const limpiar = () => router.replace(urlTienda(ESTADO_VACIO), { scroll: false });
  const buscarTexto = useCallback((texto) => navegar({ buscar: texto }), [navegar]);

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <nav aria-label="Ruta de navegación" className="text-xs text-slate-500">
        <Link href="/" className="hover:text-[#28499a]">Inicio</Link>
        <span aria-hidden="true" className="mx-1.5">/</span>
        <Link href="/productos" className="hover:text-[#28499a]">Productos</Link>
        {categoria && (
          <>
            <span aria-hidden="true" className="mx-1.5">/</span>
            <span aria-current="page" className="text-slate-700">{categoria}</span>
          </>
        )}
      </nav>

      <div className="mt-2 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 sm:text-[1.75rem]">{titulo}</h1>
          <p aria-live="polite" className="mt-0.5 text-sm text-slate-500">
            {cargando ? "Cargando…" : `${total.toLocaleString("es-AR")} ${total === 1 ? "producto" : "productos"}`}
          </p>
        </div>
      </div>

      <div className="mt-5 grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        {/* Filtros (escritorio) */}
        <aside aria-label="Filtros" className="hidden lg:block">
          <div className="sticky top-36 space-y-6 text-sm">
            <BloqueFiltro titulo="Categorías">
              <BotonFiltro activo={!categoria} onClick={() => navegar({ categoria: "", subcategoria: "", marca: "" })}>Todas</BotonFiltro>
              {categorias.map(({ valor, cantidad }) => (
                <BotonFiltro key={valor} activo={categoria === valor} onClick={() => navegar({ categoria: valor, subcategoria: "", marca: "" })} cantidad={cantidad}>
                  {valor}
                </BotonFiltro>
              ))}
            </BloqueFiltro>
            {categoria && subcategorias.length > 1 && (
              <BloqueFiltro titulo="Rubro">
                <BotonFiltro activo={!subcategoria} onClick={() => navegar({ subcategoria: "" })}>Todos</BotonFiltro>
                {subcategorias.map(({ valor, cantidad }) => (
                  <BotonFiltro key={valor} activo={subcategoria === valor} onClick={() => navegar({ subcategoria: valor })} cantidad={cantidad}>
                    {valor}
                  </BotonFiltro>
                ))}
              </BloqueFiltro>
            )}
            {marcas.length > 0 && !filaMarcas && (
              <BloqueFiltro titulo="Marcas">
                <BotonFiltro activo={!marca} onClick={() => navegar({ marca: "" })}>Todas</BotonFiltro>
                {marcas.map(({ valor, cantidad }) => (
                  <BotonFiltro key={valor} activo={marca.toLowerCase() === valor.toLowerCase()} onClick={() => navegar({ marca: valor })} cantidad={cantidad}>
                    {valor}
                  </BotonFiltro>
                ))}
              </BloqueFiltro>
            )}
            <BloqueFiltro titulo="Disponibilidad">
              <label className="flex cursor-pointer items-center gap-2 px-2 py-1 text-slate-700">
                <input type="checkbox" checked={disponible} onChange={(e) => navegar({ disponible: e.target.checked })} className="h-4 w-4 accent-[#28499a]" />
                Solo disponibles para comprar
              </label>
            </BloqueFiltro>
            <RangoPrecio key={`${estado.precio_min}|${estado.precio_max}`} estado={estado} onAplicar={navegar} />
          </div>
        </aside>

        <section aria-label="Listado de productos">
          {filaMarcas && <FilaMarcas marcas={filaMarcas} elegida={marca} onElegir={elegirMarca} />}

          {/* Barra de herramientas */}
          <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-slate-200/80 bg-white p-2 sm:p-2.5">
            <CajaBusqueda inicial={buscar} onBuscar={buscarTexto} />
            <label className="lg:hidden">
              <span className="sr-only">Categoría</span>
              <select value={categoria} onChange={(e) => navegar({ categoria: e.target.value, subcategoria: "", marca: "" })} className="campo h-9 min-h-0 w-auto py-1 text-sm">
                <option value="">Todas las categorías</option>
                {categoria && !categorias.some((c) => c.valor === categoria) && <option value={categoria}>{categoria}</option>}
                {categorias.map(({ valor }) => <option key={valor} value={valor}>{valor}</option>)}
              </select>
            </label>
            {marcas.length > 0 && !filaMarcas && (
              <label className="lg:hidden">
                <span className="sr-only">Marca</span>
                <select value={marca} onChange={(e) => navegar({ marca: e.target.value })} className="campo h-9 min-h-0 w-auto py-1 text-sm">
                  <option value="">Todas las marcas</option>
                  {marca && !marcas.some((m) => m.valor === marca) && <option value={marca}>{marca}</option>}
                  {marcas.map(({ valor }) => <option key={valor} value={valor}>{valor}</option>)}
                </select>
              </label>
            )}
            <label>
              <span className="sr-only">Ordenar por</span>
              <select value={orden} onChange={(e) => navegar({ orden: e.target.value })} className="campo h-9 min-h-0 w-auto py-1 text-sm">
                <option value="relevancia">Más relevantes</option>
                <option value="precio-asc">Menor precio</option>
                <option value="precio-desc">Mayor precio</option>
                <option value="nombre">Nombre (A-Z)</option>
              </select>
            </label>
            <label className="flex items-center gap-2 px-1 text-sm text-slate-700 lg:hidden">
              <input type="checkbox" checked={disponible} onChange={(e) => navegar({ disponible: e.target.checked })} className="h-4 w-4 accent-[#28499a]" />
              Disponibles
            </label>
            {hayFiltros && (
              <button type="button" onClick={limpiar} className="btn btn-fantasma btn-sm ml-auto">Limpiar filtros</button>
            )}
          </div>

          {textoError && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{textoError}</div>}

          {cargando && !anteriores?.length ? (
            <GrillaProductos>
              {Array.from({ length: 10 }, (_, i) => (
                <div key={i} className="aspect-[3/5] animate-pulse rounded-xl border border-slate-200/70 bg-white" />
              ))}
            </GrillaProductos>
          ) : !textoError && items.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white px-6 py-12 text-center">
              <h2 className="text-lg font-semibold text-slate-900">No encontramos productos</h2>
              <p className="mt-1 text-sm text-slate-500">Probá con otro nombre, código o categoría.</p>
              {hayFiltros && <button type="button" onClick={limpiar} className="btn btn-secundario btn-sm mt-4">Ver todos los productos</button>}
            </div>
          ) : (
            <>
              <div aria-busy={cargando} className={cargando ? "pointer-events-none opacity-50 transition-opacity" : "transition-opacity"}>
              <GrillaProductos>
                {items.map((producto) => (
                  <TarjetaProducto
                    key={producto._id || producto.codigo}
                    producto={producto}
                    onAgregar={agregar}
                    agregando={agregando === producto.codigo}
                    numeroWhatsApp={configuracion.whatsapp_numero}
                  />
                ))}
              </GrillaProductos>
              </div>
              {actual?.hayMas && (
                <div ref={centinela} className="mt-6 flex flex-col items-center gap-2">
                  <p className="text-xs text-slate-500">
                    Mostrando {items.length.toLocaleString("es-AR")} de {total.toLocaleString("es-AR")}
                  </p>
                  <button type="button" onClick={cargarMas} disabled={cargandoMas} className="btn btn-secundario">
                    {cargandoMas ? "Cargando…" : "Mostrar más productos"}
                  </button>
                </div>
              )}
            </>
          )}
        </section>
      </div>

      <Aviso aviso={aviso} onCerrar={cerrarAviso} />
    </main>
  );
}

// Busca en el servidor cuando el usuario deja de escribir.
function CajaBusqueda({ inicial, onBuscar }) {
  const [texto, setTexto] = useState(inicial);
  const [previo, setPrevio] = useState(inicial);
  // Si la búsqueda cambia desde afuera (encabezado, "Limpiar filtros"), se refleja acá
  // sin pisar lo que el usuario está escribiendo.
  if (previo !== inicial) {
    setPrevio(inicial);
    if (inicial !== texto.trim()) setTexto(inicial);
  }

  useEffect(() => {
    const termino = texto.trim();
    if (termino === inicial.trim()) return undefined;
    const temporizador = window.setTimeout(() => onBuscar(termino), ESPERA_BUSQUEDA);
    return () => window.clearTimeout(temporizador);
  }, [inicial, onBuscar, texto]);

  // Registra la búsqueda cuando el usuario deja de escribir (sin bloquear nada).
  useEffect(() => {
    const termino = texto.trim();
    if (termino.length < 2) return undefined;
    const temporizador = window.setTimeout(() => registrarActividad("busqueda", { termino }), 1200);
    return () => window.clearTimeout(temporizador);
  }, [texto]);

  return (
    <label className="relative min-w-0 flex-1 basis-full sm:basis-60">
      <span className="sr-only">Buscar en el catálogo</span>
      <input
        type="search"
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") onBuscar(texto.trim()); }}
        placeholder="Buscar por nombre, marca o código"
        maxLength={100}
        className="campo h-9 min-h-0 rounded-lg text-sm"
      />
    </label>
  );
}

function RangoPrecio({ estado, onAplicar }) {
  const [minimo, setMinimo] = useState(estado.precio_min);
  const [maximo, setMaximo] = useState(estado.precio_max);
  return (
    <BloqueFiltro titulo="Precio">
      <form
        className="flex items-center gap-1.5 px-2 py-1"
        onSubmit={(e) => { e.preventDefault(); onAplicar({ precio_min: minimo, precio_max: maximo }); }}
      >
        <input aria-label="Precio mínimo" inputMode="numeric" value={minimo} onChange={(e) => setMinimo(e.target.value)} placeholder="Mín." className="campo h-8 min-h-0 w-20 px-2 text-xs" />
        <input aria-label="Precio máximo" inputMode="numeric" value={maximo} onChange={(e) => setMaximo(e.target.value)} placeholder="Máx." className="campo h-8 min-h-0 w-20 px-2 text-xs" />
        <button type="submit" className="btn btn-fantasma btn-sm px-2">Ir</button>
      </form>
    </BloqueFiltro>
  );
}

function BloqueFiltro({ titulo, children }) {
  return (
    <div>
      <h2 className="mb-1.5 px-2 text-xs font-semibold uppercase tracking-wider text-slate-500">{titulo}</h2>
      <div className="flex max-h-72 flex-col overflow-y-auto">{children}</div>
    </div>
  );
}

function BotonFiltro({ activo, onClick, cantidad, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={activo}
      className={`flex items-center justify-between rounded-md px-2 py-1.5 text-left transition ${activo ? "bg-[#eaf0fb] font-semibold text-[#28499a]" : "text-slate-700 hover:bg-slate-100"}`}
    >
      <span className="truncate">{children}</span>
      {cantidad != null && <span className="ml-2 text-xs text-slate-400">{cantidad.toLocaleString("es-AR")}</span>}
    </button>
  );
}
