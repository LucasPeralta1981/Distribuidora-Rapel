"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { filtrarProductos, marcaVisible } from "../../lib/catalogo.mjs";
import { API_URL, getCurrentUser } from "../../lib/api";
import { useConfiguracionPublica } from "../../lib/configuracion";
import { useAgregarAlCarrito } from "../../lib/useAgregarAlCarrito";
import { registrarActividad } from "../../lib/actividad";
import Aviso from "../../components/Aviso";
import TarjetaProducto, { GrillaProductos } from "../../components/TarjetaProducto";

const POR_PAGINA = 40;

export default function ProductosPage() {
  return (
    <Suspense fallback={<main className="mx-auto max-w-7xl px-4 py-8 text-sm text-slate-500 sm:px-6">Cargando catálogo…</main>}>
      <CatalogoProductos />
    </Suspense>
  );
}

function CatalogoProductos() {
  const searchParams = useSearchParams();
  const [productos, setProductos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controlador = new AbortController();
    const usuario = getCurrentUser();
    const headers = usuario?.token ? { Authorization: `Bearer ${usuario.token}` } : undefined;
    fetch(`${API_URL}/productos/`, { headers, signal: controlador.signal })
      .then(async (respuesta) => {
        if (!respuesta.ok) throw new Error("No se pudieron obtener los productos");
        return respuesta.json();
      })
      .then((datos) => setProductos(Array.isArray(datos) ? datos : []))
      .catch((err) => {
        if (err.name !== "AbortError") {
          console.error("Error cargando productos:", err);
          setError("No se pudieron cargar los productos. Probá de nuevo en unos minutos.");
        }
      })
      .finally(() => {
        if (!controlador.signal.aborted) setCargando(false);
      });
    return () => controlador.abort();
  }, []);

  // Al cambiar la búsqueda o la categoría desde el encabezado, el listado se reinicia.
  const clave = `${searchParams.get("buscar") || ""}|${searchParams.get("categoria") || ""}|${searchParams.get("marca") || ""}`;
  return (
    <Listado
      key={clave}
      productos={productos}
      cargando={cargando}
      error={error}
      busquedaInicial={searchParams.get("buscar") || ""}
      categoriaInicial={searchParams.get("categoria") || ""}
      marcaInicial={searchParams.get("marca") || ""}
    />
  );
}

function contar(lista, obtener) {
  const mapa = new Map();
  for (const item of lista) {
    const valor = obtener(item);
    if (!valor) continue;
    mapa.set(valor, (mapa.get(valor) || 0) + 1);
  }
  return [...mapa.entries()].sort((a, b) => a[0].localeCompare(b[0], "es"));
}

function Listado({ productos, cargando, error, busquedaInicial, categoriaInicial, marcaInicial }) {
  const [busqueda, setBusqueda] = useState(busquedaInicial);
  const [categoria, setCategoria] = useState(categoriaInicial);
  const [marca, setMarca] = useState(marcaInicial);
  const [soloConStock, setSoloConStock] = useState(false);
  const [orden, setOrden] = useState("relevancia");
  const [visibles, setVisibles] = useState(POR_PAGINA);
  const { agregar, agregando, aviso, cerrarAviso } = useAgregarAlCarrito();
  const configuracion = useConfiguracionPublica();

  const catalogo = useMemo(
    () => productos.filter((producto) => producto.categoria && producto.categoria !== "string"),
    [productos]
  );
  const categorias = useMemo(() => contar(catalogo, (producto) => producto.categoria), [catalogo]);
  const marcas = useMemo(
    () => contar(catalogo.filter((producto) => !categoria || producto.categoria === categoria), marcaVisible),
    [catalogo, categoria]
  );

  const productosFiltrados = useMemo(
    () => filtrarProductos(catalogo, { busqueda, categoria, marca, soloConStock, orden }),
    [busqueda, catalogo, categoria, marca, orden, soloConStock]
  );

  // Registra la búsqueda cuando el usuario deja de escribir (sin bloquear nada).
  useEffect(() => {
    const termino = busqueda.trim();
    if (termino.length < 2) return undefined;
    const temporizador = window.setTimeout(() => registrarActividad("busqueda", { termino }), 1200);
    return () => window.clearTimeout(temporizador);
  }, [busqueda]);

  const hayFiltros = busqueda || categoria || marca || soloConStock || orden !== "relevancia";
  const titulo = busqueda ? `Resultados para “${busqueda}”` : categoria || (marca ? marca : "Todos los productos");

  function limpiar() {
    setBusqueda("");
    setCategoria("");
    setMarca("");
    setSoloConStock(false);
    setOrden("relevancia");
    setVisibles(POR_PAGINA);
  }

  const cambiar = (setter) => (valor) => {
    setter(valor);
    setVisibles(POR_PAGINA);
  };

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
            {cargando ? "Cargando…" : `${productosFiltrados.length.toLocaleString("es-AR")} ${productosFiltrados.length === 1 ? "producto" : "productos"}`}
          </p>
        </div>
      </div>

      <div className="mt-5 grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        {/* Filtros (escritorio) */}
        <aside aria-label="Filtros" className="hidden lg:block">
          <div className="sticky top-36 space-y-6 text-sm">
            <BloqueFiltro titulo="Categorías">
              <BotonFiltro activo={!categoria} onClick={() => { cambiar(setCategoria)(""); setMarca(""); }}>Todas</BotonFiltro>
              {categorias.map(([nombre, cantidad]) => (
                <BotonFiltro key={nombre} activo={categoria === nombre} onClick={() => { cambiar(setCategoria)(nombre); setMarca(""); }} cantidad={cantidad}>
                  {nombre}
                </BotonFiltro>
              ))}
            </BloqueFiltro>
            {marcas.length > 0 && (
              <BloqueFiltro titulo="Marcas">
                <BotonFiltro activo={!marca} onClick={() => cambiar(setMarca)("")}>Todas</BotonFiltro>
                {marcas.map(([nombre, cantidad]) => (
                  <BotonFiltro key={nombre} activo={marca === nombre} onClick={() => cambiar(setMarca)(nombre)} cantidad={cantidad}>
                    {nombre}
                  </BotonFiltro>
                ))}
              </BloqueFiltro>
            )}
            <BloqueFiltro titulo="Disponibilidad">
              <label className="flex cursor-pointer items-center gap-2 px-2 py-1 text-slate-700">
                <input type="checkbox" checked={soloConStock} onChange={(e) => cambiar(setSoloConStock)(e.target.checked)} className="h-4 w-4 accent-[#28499a]" />
                Solo disponibles para comprar
              </label>
            </BloqueFiltro>
          </div>
        </aside>

        <section aria-label="Listado de productos">
          {/* Barra de herramientas */}
          <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-slate-200/80 bg-white p-2 sm:p-2.5">
            <label className="relative min-w-0 flex-1 basis-full sm:basis-60">
              <span className="sr-only">Filtrar dentro del listado</span>
              <input
                type="search"
                value={busqueda}
                onChange={(e) => cambiar(setBusqueda)(e.target.value)}
                placeholder="Filtrar por nombre, marca o código"
                className="campo h-9 min-h-0 rounded-lg text-sm"
              />
            </label>
            <label className="lg:hidden">
              <span className="sr-only">Categoría</span>
              <select value={categoria} onChange={(e) => { cambiar(setCategoria)(e.target.value); setMarca(""); }} className="campo h-9 min-h-0 w-auto py-1 text-sm">
                <option value="">Todas las categorías</option>
                {categorias.map(([nombre]) => <option key={nombre} value={nombre}>{nombre}</option>)}
              </select>
            </label>
            <label>
              <span className="sr-only">Ordenar por</span>
              <select value={orden} onChange={(e) => setOrden(e.target.value)} className="campo h-9 min-h-0 w-auto py-1 text-sm">
                <option value="relevancia">Más relevantes</option>
                <option value="precio-asc">Menor precio</option>
                <option value="precio-desc">Mayor precio</option>
                <option value="nombre">Nombre (A-Z)</option>
              </select>
            </label>
            <label className="flex items-center gap-2 px-1 text-sm text-slate-700 lg:hidden">
              <input type="checkbox" checked={soloConStock} onChange={(e) => cambiar(setSoloConStock)(e.target.checked)} className="h-4 w-4 accent-[#28499a]" />
              Disponibles
            </label>
            {hayFiltros && (
              <button type="button" onClick={limpiar} className="btn btn-fantasma btn-sm ml-auto">Limpiar filtros</button>
            )}
          </div>

          {error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}

          {cargando ? (
            <GrillaProductos>
              {Array.from({ length: 10 }, (_, i) => (
                <div key={i} className="aspect-[3/5] animate-pulse rounded-xl border border-slate-200/70 bg-white" />
              ))}
            </GrillaProductos>
          ) : !error && productosFiltrados.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white px-6 py-12 text-center">
              <h2 className="text-lg font-semibold text-slate-900">No encontramos productos</h2>
              <p className="mt-1 text-sm text-slate-500">Probá con otro nombre, código o categoría.</p>
              {hayFiltros && <button type="button" onClick={limpiar} className="btn btn-secundario btn-sm mt-4">Ver todos los productos</button>}
            </div>
          ) : (
            <>
              <GrillaProductos>
                {productosFiltrados.slice(0, visibles).map((producto) => (
                  <TarjetaProducto
                    key={producto._id || producto.codigo}
                    producto={producto}
                    onAgregar={agregar}
                    agregando={agregando === producto.codigo}
                    numeroWhatsApp={configuracion.whatsapp_numero}
                  />
                ))}
              </GrillaProductos>
              {productosFiltrados.length > visibles && (
                <div className="mt-6 flex flex-col items-center gap-2">
                  <p className="text-xs text-slate-500">
                    Mostrando {visibles.toLocaleString("es-AR")} de {productosFiltrados.length.toLocaleString("es-AR")}
                  </p>
                  <button type="button" onClick={() => setVisibles((v) => v + POR_PAGINA)} className="btn btn-secundario">
                    Mostrar más productos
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
      {cantidad != null && <span className="ml-2 text-xs text-slate-400">{cantidad}</span>}
    </button>
  );
}
