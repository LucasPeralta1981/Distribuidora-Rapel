"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import ImagenProducto from "../../../lib/ImagenProducto";
import { esAdminLocal, faltaEnServidor, mensajeError, pedidoAdmin } from "../../../lib/admin";
import { codigoVisible, marcaVisible } from "../../../lib/catalogo.mjs";
import { FILTROS_ADMIN_VACIOS, rutaListadoAdmin, valoresFaceta } from "../../../lib/paginacion.mjs";
import { calcularPrecio, coeficienteDesdePorcentaje, formatearPrecio } from "../../../lib/tienda.mjs";
import {
  ACCIONES_ESTADO,
  confirmacionEstadoMasivo,
  conteosCategorias,
  cuerpoEstadoMasivo,
  esCategoriaSoloConsulta,
  etiquetaConCantidad,
  resumenEstadoMasivo,
  rubrosDesdeRespuesta,
  rutaRubros,
  validarEstadoMasivo,
} from "../../../lib/estadoMasivo.mjs";
import {
  PLAZOS_PRODUCTO,
  confirmacionTienda,
  cuerpoTienda,
  estaEnTienda,
  hayFiltroTienda,
  resumenTienda,
} from "../../../lib/disponibilidad.mjs";

const REDONDEOS = [
  ["peso", "Al peso"],
  ["10", "A $10"],
  ["100", "A $100"],
  ["centavos", "Con centavos"],
];

function baseDe(producto) {
  return producto.precio_base ?? producto.precio ?? null;
}

function coefDe(producto) {
  return Number(producto.coeficiente || 1);
}

// Rubros (subcategorías, ej. Repuestos → FRENOS) de una categoría, con cantidad.
// ``rubros`` queda en null si el backend todavía no los conoce (hay que redesplegar).
function useRubros(categoria, estado = "activos") {
  const [estadoRubros, setEstadoRubros] = useState({ clave: "", rubros: null });
  const nombre = String(categoria || "").trim();
  const clave = nombre ? `${nombre}|${estado}` : "";
  useEffect(() => {
    if (!clave || !esAdminLocal()) return undefined;
    let activo = true;
    pedidoAdmin(rutaRubros(nombre, estado)).then((r) => {
      if (activo) setEstadoRubros({ clave, rubros: r.ok ? rubrosDesdeRespuesta(r.datos) : null });
    });
    return () => {
      activo = false;
    };
  }, [clave, nombre, estado]);
  if (!clave) return { rubros: [], cargando: false };
  if (estadoRubros.clave !== clave) return { rubros: [], cargando: true };
  return { rubros: estadoRubros.rubros, cargando: false };
}

function opcionesCategoria(categorias, conteos) {
  return categorias.map((c) => <option key={c} value={c}>{etiquetaConCantidad({ valor: c, cantidad: conteos?.[c] ?? null })}</option>);
}

export default function AdminProductosPage() {
  const router = useRouter();
  const [filtros, setFiltros] = useState(FILTROS_ADMIN_VACIOS);
  const [busqueda, setBusqueda] = useState("");
  const [pagina, setPagina] = useState(1);
  const [recarga, setRecarga] = useState(0);
  const [resultado, setResultado] = useState(null);
  const [opciones, setOpciones] = useState({ categorias: [], marcas: [], proveedores: [], tipos: [], conteos: {} });
  const [subcategoriasFaceta, setSubcategoriasFaceta] = useState({ categoria: "", lista: [] });
  const [aviso, setAviso] = useState(null);
  const [editando, setEditando] = useState(null);
  // Selección de filas para "Agregar a la tienda / Sacar de la tienda".
  const [seleccion, setSeleccion] = useState(() => new Set());
  // Cambios del interruptor aplicados en esta vista (sin recargar la tabla).
  const [enTienda, setEnTienda] = useState({});
  const [cambiandoTienda, setCambiandoTienda] = useState("");
  const [masivoTienda, setMasivoTienda] = useState(null);

  const clave = `${rutaListadoAdmin(filtros, { pagina })}#${recarga}`;

  useEffect(() => {
    if (!esAdminLocal()) {
      router.replace("/login");
      return undefined;
    }
    let activo = true;
    pedidoAdmin(rutaListadoAdmin(filtros, { pagina, facetas: pagina === 1 })).then((r) => {
      if (!activo) return;
      if (r.ok && Array.isArray(r.datos?.items)) {
        setResultado({ clave, ...r.datos });
        if (Array.isArray(r.datos?.facetas?.subcategorias)) {
          setSubcategoriasFaceta({ categoria: filtros.categoria, lista: r.datos.facetas.subcategorias });
        }
      } else {
        setResultado({ clave, items: [], total: 0, error: true });
        setAviso({
          tipo: "error",
          texto: faltaEnServidor(r.status)
            ? "El servidor todavía no tiene el listado paginado. Hay que redesplegar el backend."
            : mensajeError(r, "No se pudieron cargar los productos."),
        });
      }
    });
    return () => {
      activo = false;
    };
  }, [clave, filtros, pagina, router]);

  // Opciones de los selectores (rubros, marcas, proveedores, tipos), sin bajar el catálogo.
  useEffect(() => {
    if (!esAdminLocal()) return undefined;
    let activo = true;
    pedidoAdmin("/productos/admin/opciones").then((r) => {
      if (activo && r.ok && r.datos) {
        setOpciones({
          categorias: valoresFaceta(r.datos.categorias),
          marcas: valoresFaceta(r.datos.marcas),
          proveedores: valoresFaceta(r.datos.proveedores),
          tipos: valoresFaceta(r.datos.tipos),
          conteos: conteosCategorias(r.datos),
        });
      }
    });
    return () => {
      activo = false;
    };
  }, [recarga]);

  // La búsqueda va al servidor cuando se deja de escribir.
  useEffect(() => {
    const termino = busqueda.trim();
    if (termino === filtros.buscar) return undefined;
    const id = window.setTimeout(() => {
      setFiltros((f) => ({ ...f, buscar: termino }));
      setPagina(1);
      setSeleccion(new Set());
    }, 400);
    return () => window.clearTimeout(id);
  }, [busqueda, filtros.buscar]);

  const actual = resultado?.clave === clave ? resultado : null;
  const cargando = !actual;
  const items = actual?.items ?? resultado?.items ?? [];
  const total = actual?.total ?? 0;
  const paginas = actual?.paginas ?? 0;
  const facetas = resultado?.facetas;
  const categorias = opciones.categorias.length ? opciones.categorias : valoresFaceta(facetas?.categorias);
  const marcas = opciones.marcas.length ? opciones.marcas : valoresFaceta(facetas?.marcas);
  const proveedores = opciones.proveedores.length ? opciones.proveedores : valoresFaceta(facetas?.proveedores);
  const rubrosLista = useRubros(filtros.categoria, filtros.estado);
  // Si el backend es viejo, los rubros salen de las facetas del listado (página 1).
  const rubrosFiltro = rubrosLista.rubros
    ?? (subcategoriasFaceta.categoria === filtros.categoria ? subcategoriasFaceta.lista : []);

  const cambiarFiltro = (campo) => (e) => {
    const valor = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    // Al cambiar de categoría se limpia el rubro (depende de la categoría).
    setFiltros((f) => ({ ...f, [campo]: valor, ...(campo === "categoria" ? { subcategoria: "" } : {}) }));
    setPagina(1);
    setSeleccion(new Set());
  };
  const recargar = () => {
    setEnTienda({});
    setRecarga((n) => n + 1);
  };

  const disponibleEnTienda = (p) => (p.codigo in enTienda ? enTienda[p.codigo] : estaEnTienda(p));

  async function alternarTienda(producto) {
    const nuevo = !disponibleEnTienda(producto);
    setCambiandoTienda(producto.codigo);
    const r = await pedidoAdmin(`/productos/${encodeURIComponent(producto.codigo)}/tienda`, {
      method: "PATCH",
      body: JSON.stringify({ disponible: nuevo }),
    });
    setCambiandoTienda("");
    if (!r.ok) {
      setAviso({
        tipo: "error",
        texto: faltaEnServidor(r.status)
          ? "El servidor todavía no tiene el interruptor de la tienda. Hay que redesplegar el backend."
          : mensajeError(r, "No se pudo cambiar la disponibilidad."),
      });
      return;
    }
    setEnTienda((m) => ({ ...m, [producto.codigo]: nuevo }));
    setAviso({ tipo: "exito", texto: nuevo ? `"${producto.nombre}" ya está a la venta en la tienda.` : `"${producto.nombre}" salió de la tienda (sigue acá en el panel).` });
  }

  function alternarSeleccion(codigo) {
    setSeleccion((actual) => {
      const nueva = new Set(actual);
      if (nueva.has(codigo)) nueva.delete(codigo);
      else nueva.add(codigo);
      return nueva;
    });
  }

  function alternarPagina(marcar) {
    setSeleccion((actual) => {
      const nueva = new Set(actual);
      for (const p of items) {
        if (marcar) nueva.add(p.codigo);
        else nueva.delete(p.codigo);
      }
      return nueva;
    });
  }

  // Paso 1: cuenta cuántos cambian (vista previa) y pide confirmación.
  async function prepararTienda(accion) {
    const codigos = Array.from(seleccion);
    if (!hayFiltroTienda(filtros, codigos)) {
      setAviso({ tipo: "info", texto: "Elegí un filtro (proveedor, categoría, marca, búsqueda…) o seleccioná productos antes de agregar o sacar en forma masiva." });
      return;
    }
    setMasivoTienda({ accion, cargando: true, codigos });
    const r = await pedidoAdmin("/productos/estado-masivo", { method: "POST", body: JSON.stringify(cuerpoTienda(filtros, { accion, codigos })) });
    if (!r.ok) {
      setMasivoTienda(null);
      setAviso({ tipo: "error", texto: mensajeError(r, "No se pudo contar los productos.") });
      return;
    }
    setMasivoTienda({ accion, codigos, vista: r.datos, ...confirmacionTienda(r.datos, accion, { seleccion: codigos.length }) });
  }

  // Paso 2: aplica (queda en Auditoría).
  async function confirmarTienda() {
    if (!masivoTienda?.puede) return;
    const { accion, codigos } = masivoTienda;
    setMasivoTienda((m) => ({ ...m, aplicando: true }));
    const r = await pedidoAdmin("/productos/estado-masivo", {
      method: "POST",
      body: JSON.stringify(cuerpoTienda(filtros, { accion, codigos, dryRun: false })),
    });
    setMasivoTienda(null);
    if (!r.ok) {
      setAviso({ tipo: "error", texto: mensajeError(r, "No se pudo aplicar el cambio.") });
      return;
    }
    setSeleccion(new Set());
    setAviso({ tipo: "exito", texto: resumenTienda(r.datos, accion) });
    recargar();
  }

  async function eliminar(producto) {
    if (!window.confirm(`¿Eliminar "${producto.nombre}" (código ${producto.codigo})?\n\nDeja de verse en la tienda. Los pedidos anteriores no se modifican.`)) return;
    const r = await pedidoAdmin(`/productos/${encodeURIComponent(producto.codigo)}`, { method: "DELETE" });
    if (!r.ok) {
      setAviso({ tipo: "error", texto: mensajeError(r, "No se pudo eliminar el producto.") });
      return;
    }
    setAviso({ tipo: "exito", texto: `Se eliminó "${producto.nombre}".` });
    recargar();
  }

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Productos y precios</h1>
          <p className="mt-1 text-sm text-slate-500">
            Editá, eliminá y actualizá precios. Precio al público = precio base × coeficiente.
          </p>
        </div>
        <Link href="/admin/cargar-producto" className="btn btn-primario btn-sm">+ Cargar producto</Link>
      </div>

      {aviso && (
        <div role={aviso.tipo === "error" ? "alert" : "status"} className={`mt-4 rounded-lg border px-4 py-3 text-sm ${aviso.tipo === "error" ? "border-red-200 bg-red-50 text-red-800" : aviso.tipo === "info" ? "border-amber-200 bg-amber-50 text-amber-900" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`}>
          {aviso.texto}
        </div>
      )}

      <PreciosMasivos
        categorias={categorias}
        conteos={opciones.conteos}
        marcas={marcas}
        proveedores={proveedores}
        tipos={opciones.tipos}
        onAplicado={(texto) => {
          setAviso({ tipo: "exito", texto });
          recargar();
        }}
      />

      <EstadoMasivo
        categorias={categorias}
        conteos={opciones.conteos}
        marcas={marcas}
        proveedores={proveedores}
        onAplicado={(texto) => {
          setAviso({ tipo: "exito", texto });
          recargar();
        }}
      />

      <section className="tarjeta mt-6 overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 p-3">
          <input
            type="search"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar por nombre, código, marca o modelo"
            className="campo h-9 min-h-0 max-w-sm text-sm"
            aria-label="Buscar productos"
            maxLength={100}
          />
          <select value={filtros.categoria} onChange={cambiarFiltro("categoria")} className="campo h-9 min-h-0 w-auto py-1 text-sm" aria-label="Categoría">
            <option value="">Todas las categorías</option>
            {opcionesCategoria(categorias, opciones.conteos)}
          </select>
          <select
            value={filtros.subcategoria}
            onChange={cambiarFiltro("subcategoria")}
            disabled={!filtros.categoria || (!rubrosFiltro.length && !filtros.subcategoria)}
            className="campo h-9 min-h-0 w-auto max-w-56 py-1 text-sm"
            aria-label="Rubro"
            title={filtros.categoria ? "Rubro dentro de la categoría" : "Elegí primero una categoría"}
          >
            <option value="">{!filtros.categoria ? "Rubro (elegí categoría)" : rubrosLista.cargando ? "Cargando rubros…" : "Todos los rubros"}</option>
            {filtros.subcategoria && !rubrosFiltro.some((r) => r.valor === filtros.subcategoria) && (
              <option value={filtros.subcategoria}>{filtros.subcategoria}</option>
            )}
            {rubrosFiltro.map((r) => <option key={r.valor} value={r.valor}>{etiquetaConCantidad(r)}</option>)}
          </select>
          <select value={filtros.marca} onChange={cambiarFiltro("marca")} className="campo h-9 min-h-0 w-auto max-w-44 py-1 text-sm" aria-label="Marca">
            <option value="">Todas las marcas</option>
            {marcas.map((c) => <option key={c}>{c}</option>)}
          </select>
          <select value={filtros.proveedor} onChange={cambiarFiltro("proveedor")} className="campo h-9 min-h-0 w-auto py-1 text-sm" aria-label="Proveedor">
            <option value="">Todos los proveedores</option>
            {proveedores.map((c) => <option key={c}>{c}</option>)}
          </select>
          <select value={filtros.estado} onChange={cambiarFiltro("estado")} className="campo h-9 min-h-0 w-auto py-1 text-sm" aria-label="Estado">
            <option value="activos">Disponibles en la tienda</option>
            <option value="inactivos">No disponibles</option>
            <option value="todos">Todos (en la tienda y no)</option>
          </select>
          <select value={filtros.venta} onChange={cambiarFiltro("venta")} className="campo h-9 min-h-0 w-auto py-1 text-sm" aria-label="Venta">
            <option value="">Venta: todas</option>
            <option value="habilitada">Venta habilitada</option>
            <option value="consulta">Solo consulta</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-slate-600">
            <input type="checkbox" checked={filtros.sin_sku} onChange={cambiarFiltro("sin_sku")} className="h-4 w-4 accent-[#243f8c]" /> Sin SKU
          </label>
          <p className="ml-auto text-xs text-slate-500">
            {cargando
              ? "Cargando…"
              : `${total.toLocaleString("es-AR")} de ${Number(actual?.total_catalogo ?? total).toLocaleString("es-AR")} productos · ${Number(actual?.sin_sku ?? 0).toLocaleString("es-AR")} sin SKU`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-slate-50/70 px-3 py-2 text-sm" aria-label="Disponibilidad en la tienda">
          <span className="font-medium text-slate-700">
            {seleccion.size
              ? `${seleccion.size.toLocaleString("es-AR")} seleccionado${seleccion.size === 1 ? "" : "s"}:`
              : "Con los filtros de arriba:"}
          </span>
          <button type="button" onClick={() => prepararTienda("agregar")} disabled={Boolean(masivoTienda)} className="btn btn-secundario btn-sm">Agregar a la tienda</button>
          <button type="button" onClick={() => prepararTienda("sacar")} disabled={Boolean(masivoTienda)} className="btn btn-secundario btn-sm">Sacar de la tienda</button>
          {seleccion.size > 0 && (
            <button type="button" onClick={() => setSeleccion(new Set())} className="btn btn-fantasma btn-sm">Limpiar selección</button>
          )}
          <span className="text-xs text-slate-500">Antes de aplicar te mostramos cuántos productos cambian. Lo que sacás no se borra: queda en «No disponibles».</span>
        </div>
        {masivoTienda && (
          <div role="alertdialog" aria-live="polite" className="flex flex-wrap items-center gap-3 border-b border-amber-200 bg-amber-50 px-3 py-3 text-sm text-amber-900">
            <p className="min-w-0 flex-1">{masivoTienda.cargando ? "Contando productos…" : masivoTienda.texto}</p>
            {!masivoTienda.cargando && masivoTienda.puede && (
              <button type="button" onClick={confirmarTienda} disabled={masivoTienda.aplicando} className="btn btn-primario btn-sm">
                {masivoTienda.aplicando ? "Aplicando…" : `Sí, ${masivoTienda.accion === "sacar" ? "sacar" : "agregar"} ${Number(masivoTienda.vista?.afectados || 0).toLocaleString("es-AR")}`}
              </button>
            )}
            <button type="button" onClick={() => setMasivoTienda(null)} disabled={masivoTienda.aplicando} className="btn btn-fantasma btn-sm">{masivoTienda.puede ? "Cancelar" : "Cerrar"}</button>
          </div>
        )}

        <div className={`overflow-x-auto ${cargando ? "opacity-60" : ""}`}>
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="w-8 px-3 py-2">
                  <input
                    type="checkbox"
                    aria-label="Seleccionar todos los de esta página"
                    checked={items.length > 0 && items.every((p) => seleccion.has(p.codigo))}
                    onChange={(e) => alternarPagina(e.target.checked)}
                    className="h-4 w-4 accent-[#243f8c]"
                  />
                </th>
                <th className="px-3 py-2">Código</th>
                <th className="px-3 py-2">Producto</th>
                <th className="px-3 py-2">Categoría</th>
                <th className="px-3 py-2 text-right">Base</th>
                <th className="px-3 py-2 text-right">Coef.</th>
                <th className="px-3 py-2 text-right">Precio</th>
                <th className="px-3 py-2">En la tienda</th>
                <th className="px-3 py-2">Venta</th>
                <th className="px-3 py-2 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((p) => (
                <tr key={p._id || p.codigo} className={`hover:bg-slate-50/70 ${disponibleEnTienda(p) ? "" : "bg-slate-50/60 text-slate-500"}`}>
                  <td className="px-3 py-2">
                    <input
                      type="checkbox"
                      aria-label={`Seleccionar ${p.nombre}`}
                      checked={seleccion.has(p.codigo)}
                      onChange={() => alternarSeleccion(p.codigo)}
                      className="h-4 w-4 accent-[#243f8c]"
                    />
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 font-mono text-xs text-slate-600">{codigoVisible(p)}</td>
                  <td className="max-w-xs px-3 py-2">
                    <p className="line-clamp-2 text-slate-800">{p.nombre}</p>
                    <p className="text-xs text-slate-400">{marcaVisible(p) || "Sin marca"}{p.proveedor ? ` · ${p.proveedor}` : ""}</p>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-slate-600">{p.categoria}{p.tipo ? <span className="block text-xs text-slate-400">{p.tipo}</span> : null}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-right text-slate-600">{baseDe(p) == null ? "—" : formatearPrecio(baseDe(p))}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-right text-slate-600">{coefDe(p).toLocaleString("es-AR", { maximumFractionDigits: 4 })}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-right font-semibold text-slate-900">{p.precio == null ? "—" : formatearPrecio(p.precio)}</td>
                  <td className="whitespace-nowrap px-3 py-2">
                    <button
                      type="button"
                      role="switch"
                      aria-checked={disponibleEnTienda(p)}
                      aria-label={`Disponible en la tienda: ${p.nombre}`}
                      onClick={() => alternarTienda(p)}
                      disabled={cambiandoTienda === p.codigo}
                      title={disponibleEnTienda(p) ? "Se ve en la tienda. Tocá para sacarlo." : "No se ve en la tienda. Tocá para agregarlo."}
                      className="inline-flex items-center gap-2 disabled:opacity-50"
                    >
                      <span className={`relative inline-block h-5 w-9 rounded-full transition ${disponibleEnTienda(p) ? "bg-emerald-500" : "bg-slate-300"}`}>
                        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition ${disponibleEnTienda(p) ? "left-[18px]" : "left-0.5"}`} />
                      </span>
                      <span className={`text-xs ${disponibleEnTienda(p) ? "text-emerald-700" : "text-slate-500"}`}>{disponibleEnTienda(p) ? "Sí" : "No"}</span>
                    </button>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2">
                    {p.venta_habilitada === false
                      ? <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">Solo consulta</span>
                      : <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-700">Habilitada</span>}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-right">
                    <div className="inline-flex gap-1.5">
                      <button type="button" onClick={() => setEditando(p)} className="btn btn-secundario btn-sm">Editar</button>
                      <Link href={`/admin/comparador?codigo=${encodeURIComponent(p.codigo)}`} className="btn btn-fantasma btn-sm">Proveedores</Link>
                      {disponibleEnTienda(p) && <button type="button" onClick={() => eliminar(p)} className="btn btn-peligro btn-sm">Eliminar</button>}
                    </div>
                  </td>
                </tr>
              ))}
              {!cargando && items.length === 0 && (
                <tr><td colSpan={10} className="px-3 py-8 text-center text-sm text-slate-500">No hay productos con estos filtros.</td></tr>
              )}
            </tbody>
          </table>
        </div>
        {paginas > 1 && (
          <nav aria-label="Páginas" className="flex flex-wrap items-center justify-center gap-2 border-t border-slate-100 p-3 text-sm">
            <button type="button" onClick={() => setPagina(1)} disabled={pagina <= 1} className="btn btn-fantasma btn-sm">« Primera</button>
            <button type="button" onClick={() => setPagina((n) => Math.max(1, n - 1))} disabled={pagina <= 1} className="btn btn-secundario btn-sm">‹ Anterior</button>
            <span className="px-2 text-slate-600">Página {pagina.toLocaleString("es-AR")} de {paginas.toLocaleString("es-AR")}</span>
            <button type="button" onClick={() => setPagina((n) => Math.min(paginas, n + 1))} disabled={pagina >= paginas} className="btn btn-secundario btn-sm">Siguiente ›</button>
            <button type="button" onClick={() => setPagina(paginas)} disabled={pagina >= paginas} className="btn btn-fantasma btn-sm">Última »</button>
          </nav>
        )}
      </section>

      {editando && (
        <EditarProducto
          producto={editando}
          categorias={categorias}
          onCerrar={() => setEditando(null)}
          onGuardado={(texto) => {
            setEditando(null);
            setAviso({ tipo: "exito", texto });
            recargar();
          }}
        />
      )}
    </main>
  );
}

// ---------------------------------------------------------------------------
// Precios masivos: filtro + coeficiente o porcentaje, con vista previa.
// ---------------------------------------------------------------------------
function PreciosMasivos({ categorias, conteos, marcas, proveedores, tipos, onAplicado }) {
  const [filtro, setFiltro] = useState({ categoria: "", marca: "", proveedor: "", tipo: "", texto: "" });
  const [modo, setModo] = useState("porcentaje");
  const [valor, setValor] = useState("");
  const [redondeo, setRedondeo] = useState("peso");
  const [previa, setPrevia] = useState(null);
  const [error, setError] = useState("");
  const [trabajando, setTrabajando] = useState(false);
  const [noDisponible, setNoDisponible] = useState(false);

  function cuerpo(dryRun) {
    const datos = { redondeo, dry_run: dryRun };
    for (const [clave, texto] of Object.entries(filtro)) if (texto.trim()) datos[clave] = texto.trim();
    datos[modo] = Number(String(valor).replace(",", "."));
    return datos;
  }

  async function enviar(dryRun) {
    setError("");
    if (valor === "" || !Number.isFinite(Number(String(valor).replace(",", ".")))) {
      setError(modo === "porcentaje" ? "Ingresá el margen en % (ej.: 35)." : "Ingresá el coeficiente (ej.: 1.35).");
      return;
    }
    if (!Object.values(filtro).some((v) => v.trim())) {
      setError("Elegí al menos un filtro: categoría, rubro, marca, proveedor o texto.");
      return;
    }
    if (!dryRun && !window.confirm(`Se van a actualizar ${previa?.afectados ?? "los"} precios. ¿Confirmás?`)) return;
    setTrabajando(true);
    const resultado = await pedidoAdmin("/productos/precios-masivo", { method: "POST", body: JSON.stringify(cuerpo(dryRun)) });
    setTrabajando(false);
    if (!resultado.ok) {
      if (faltaEnServidor(resultado.status)) setNoDisponible(true);
      else setError(mensajeError(resultado));
      return;
    }
    if (dryRun) {
      setPrevia(resultado.datos);
    } else {
      setPrevia(null);
      onAplicado(`Precios actualizados: ${resultado.datos.afectados} productos con coeficiente ${resultado.datos.coeficiente}.`);
    }
  }

  const cambiarFiltro = (clave) => (e) => {
    setFiltro((f) => ({ ...f, [clave]: e.target.value, ...(clave === "categoria" ? { tipo: "" } : {}) }));
    setPrevia(null);
  };
  const { rubros, cargando: cargandoRubros } = useRubros(filtro.categoria);

  return (
    <section aria-labelledby="titulo-masivo" className="tarjeta mt-6 p-4 sm:p-5">
      <h2 id="titulo-masivo" className="text-lg font-bold text-slate-900">Actualizar precios en forma masiva</h2>
      <p className="mt-1 text-sm text-slate-500">
        Elegí qué productos (por categoría y rubro, marca, proveedor o texto) y el margen sobre el precio base. Primero mirá la vista previa; nada se guarda hasta que tocás &quot;Aplicar&quot;.
      </p>

      {noDisponible ? (
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          El servidor todavía no tiene esta función. Hay que redesplegar el backend (ver deploy_backend.md) y volver a intentar.
        </p>
      ) : (
        <>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Campo etiqueta="Categoría">
              <select value={filtro.categoria} onChange={cambiarFiltro("categoria")} className="campo text-sm">
                <option value="">Cualquiera</option>
                {opcionesCategoria(categorias, conteos)}
              </select>
            </Campo>
            <CampoRubro
              categoria={filtro.categoria}
              valor={filtro.tipo}
              onChange={cambiarFiltro("tipo")}
              rubros={rubros}
              cargando={cargandoRubros}
              tipos={tipos}
            />
            <Campo etiqueta="Marca">
              <select value={filtro.marca} onChange={cambiarFiltro("marca")} className="campo text-sm">
                <option value="">Cualquiera</option>
                {marcas.map((c) => <option key={c}>{c}</option>)}
              </select>
            </Campo>
            <Campo etiqueta="Proveedor">
              <select value={filtro.proveedor} onChange={cambiarFiltro("proveedor")} className="campo text-sm">
                <option value="">Cualquiera</option>
                {proveedores.map((c) => <option key={c}>{c}</option>)}
              </select>
            </Campo>
            <Campo etiqueta="Nombre contiene">
              <input value={filtro.texto} onChange={cambiarFiltro("texto")} placeholder="Ej.: amoladora" className="campo text-sm" />
            </Campo>
          </div>

          <div className="mt-3 flex flex-wrap items-end gap-3">
            <Campo etiqueta="Cómo">
              <select value={modo} onChange={(e) => { setModo(e.target.value); setPrevia(null); }} className="campo text-sm">
                <option value="porcentaje">Margen en % sobre la base</option>
                <option value="coeficiente">Coeficiente (ej.: 1.35)</option>
              </select>
            </Campo>
            <Campo etiqueta={modo === "porcentaje" ? "Margen %" : "Coeficiente"}>
              <input value={valor} onChange={(e) => { setValor(e.target.value); setPrevia(null); }} inputMode="decimal" placeholder={modo === "porcentaje" ? "35" : "1.35"} className="campo w-32 text-sm" />
            </Campo>
            <Campo etiqueta="Redondeo">
              <select value={redondeo} onChange={(e) => { setRedondeo(e.target.value); setPrevia(null); }} className="campo text-sm">
                {REDONDEOS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
              </select>
            </Campo>
            <button type="button" onClick={() => enviar(true)} disabled={trabajando} className="btn btn-secundario">
              {trabajando ? "Calculando…" : "Vista previa"}
            </button>
            <button type="button" onClick={() => enviar(false)} disabled={trabajando || !previa || previa.afectados === 0} className="btn btn-primario">
              Aplicar
            </button>
          </div>
          {modo === "porcentaje" && valor !== "" && Number.isFinite(Number(String(valor).replace(",", "."))) && (
            <p className="mt-2 text-xs text-slate-500">
              Equivale a coeficiente {coeficienteDesdePorcentaje(Number(String(valor).replace(",", "."))).toLocaleString("es-AR", { maximumFractionDigits: 4 })}. 0 % = precio base.
            </p>
          )}
          {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}

          {previa && (
            <div className="mt-4 rounded-lg border border-slate-200">
              <p className="border-b border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">
                <strong>{previa.afectados}</strong> productos cambian (suben {previa.suben}, bajan {previa.bajan}).
                {previa.sin_precio_base > 0 && <> {previa.sin_precio_base} sin precio base quedan igual.</>}
                {previa.afectados > previa.vista_previa.length && <> Se muestran los primeros {previa.vista_previa.length}.</>}
              </p>
              <div className="max-h-80 overflow-auto">
                <table className="min-w-full text-xs">
                  <thead className="sticky top-0 bg-white text-left text-slate-500">
                    <tr><th className="px-3 py-1.5">Código</th><th className="px-3 py-1.5">Producto</th><th className="px-3 py-1.5 text-right">Base</th><th className="px-3 py-1.5 text-right">Actual</th><th className="px-3 py-1.5 text-right">Nuevo</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {previa.vista_previa.map((c) => (
                      <tr key={c.codigo}>
                        <td className="px-3 py-1.5 font-mono">{c.codigo}</td>
                        <td className="px-3 py-1.5">{c.nombre}</td>
                        <td className="px-3 py-1.5 text-right">{formatearPrecio(c.precio_base)}</td>
                        <td className="px-3 py-1.5 text-right">{c.precio_actual == null ? "—" : formatearPrecio(c.precio_actual)}</td>
                        <td className={`px-3 py-1.5 text-right font-semibold ${c.precio_nuevo > (c.precio_actual ?? 0) ? "text-red-700" : c.precio_nuevo < (c.precio_actual ?? 0) ? "text-emerald-700" : "text-slate-700"}`}>{formatearPrecio(c.precio_nuevo)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}

// Rubro dependiente de la categoría (con cantidad). Sin categoría o con un
// backend viejo, cae a la lista de tipos de siempre.
function CampoRubro({ categoria, valor, onChange, rubros, cargando, tipos = [] }) {
  const conRubros = Boolean(categoria) && Array.isArray(rubros) && (rubros.length > 0 || cargando);
  if (conRubros) {
    return (
      <Campo etiqueta="Rubro">
        <select value={valor} onChange={onChange} className="campo text-sm">
          <option value="">{cargando ? "Cargando rubros…" : `Todos (${categoria})`}</option>
          {valor && !rubros.some((r) => r.valor === valor) && <option value={valor}>{valor}</option>}
          {rubros.map((r) => <option key={r.valor} value={r.valor}>{etiquetaConCantidad(r)}</option>)}
        </select>
      </Campo>
    );
  }
  return (
    <Campo etiqueta={categoria ? "Rubro / tipo" : "Rubro / tipo (elegí categoría)"}>
      {tipos.length ? (
        <select value={valor} onChange={onChange} className="campo text-sm">
          <option value="">Cualquiera</option>
          {tipos.map((c) => <option key={c}>{c}</option>)}
        </select>
      ) : (
        <input value={valor} onChange={onChange} placeholder="Ej.: FRENOS" className="campo text-sm" />
      )}
    </Campo>
  );
}

// ---------------------------------------------------------------------------
// Venta y visibilidad masivas: habilitar / sólo consulta, mostrar / ocultar.
// ---------------------------------------------------------------------------
const FILTRO_ESTADO_VACIO = { categoria: "", rubro: "", marca: "", proveedor: "", texto: "" };

function EstadoMasivo({ categorias, conteos, marcas, proveedores, onAplicado }) {
  const [filtro, setFiltro] = useState(FILTRO_ESTADO_VACIO);
  const [accion, setAccion] = useState("habilitar_venta");
  const [estado, setEstado] = useState("activos");
  const [motivo, setMotivo] = useState("");
  const [previa, setPrevia] = useState(null);
  const [error, setError] = useState("");
  const [trabajando, setTrabajando] = useState(false);
  const [noDisponible, setNoDisponible] = useState(false);

  const esVenta = accion === "habilitar_venta" || accion === "solo_consulta";
  const estadoRubros = accion === "mostrar" ? "inactivos" : accion === "ocultar" ? "activos" : estado;
  const { rubros, cargando: cargandoRubros } = useRubros(filtro.categoria, estadoRubros);
  const avisoCategoria = accion === "habilitar_venta" && esCategoriaSoloConsulta(filtro.categoria);

  const limpiar = () => {
    setPrevia(null);
    setError("");
  };
  const cambiarFiltro = (clave) => (e) => {
    setFiltro((f) => ({ ...f, [clave]: e.target.value, ...(clave === "categoria" ? { rubro: "" } : {}) }));
    limpiar();
  };

  async function enviar(dryRun) {
    const problema = validarEstadoMasivo(filtro, { accion, dryRun, motivo });
    if (problema) {
      setError(problema);
      return;
    }
    if (!dryRun && !window.confirm(confirmacionEstadoMasivo(previa))) return;
    setError("");
    setTrabajando(true);
    const resultado = await pedidoAdmin("/productos/estado-masivo", {
      method: "POST",
      body: JSON.stringify(cuerpoEstadoMasivo(filtro, { accion, estado, dryRun, motivo })),
    });
    setTrabajando(false);
    if (!resultado.ok) {
      if (faltaEnServidor(resultado.status)) setNoDisponible(true);
      else setError(mensajeError(resultado));
      return;
    }
    if (dryRun) {
      setPrevia(resultado.datos);
    } else {
      setPrevia(null);
      setMotivo("");
      onAplicado(resumenEstadoMasivo(resultado.datos));
    }
  }

  return (
    <section aria-labelledby="titulo-estado-masivo" className="tarjeta mt-6 p-4 sm:p-5">
      <h2 id="titulo-estado-masivo" className="text-lg font-bold text-slate-900">Venta y visibilidad en forma masiva</h2>
      <p className="mt-1 text-sm text-slate-500">
        Habilitá la venta, pasá a sólo consulta, mostrá u ocultá en la tienda todos los productos de un filtro (ej.: Repuestos → FRENOS → una marca). Primero la vista previa; nada se guarda hasta que tocás &quot;Aplicar&quot;.
      </p>

      {noDisponible ? (
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          Esta función requiere actualizar el backend (redesplegar Cloud Run, ver deploy_backend.md). Mientras tanto podés cambiar los productos de a uno con &quot;Editar&quot;.
        </p>
      ) : (
        <>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Campo etiqueta="Categoría">
              <select value={filtro.categoria} onChange={cambiarFiltro("categoria")} className="campo text-sm">
                <option value="">Cualquiera</option>
                {opcionesCategoria(categorias, conteos)}
              </select>
            </Campo>
            {filtro.categoria && rubros === null ? (
              <Campo etiqueta="Rubro">
                <input value={filtro.rubro} onChange={cambiarFiltro("rubro")} placeholder="Ej.: FRENOS" className="campo text-sm" />
              </Campo>
            ) : (
              <Campo etiqueta="Rubro">
                <select value={filtro.rubro} onChange={cambiarFiltro("rubro")} disabled={!filtro.categoria} className="campo text-sm">
                  <option value="">{!filtro.categoria ? "Elegí categoría" : cargandoRubros ? "Cargando rubros…" : "Todos"}</option>
                  {(rubros || []).map((r) => <option key={r.valor} value={r.valor}>{etiquetaConCantidad(r)}</option>)}
                </select>
              </Campo>
            )}
            <Campo etiqueta="Marca">
              <select value={filtro.marca} onChange={cambiarFiltro("marca")} className="campo text-sm">
                <option value="">Cualquiera</option>
                {marcas.map((c) => <option key={c}>{c}</option>)}
              </select>
            </Campo>
            <Campo etiqueta="Proveedor">
              <select value={filtro.proveedor} onChange={cambiarFiltro("proveedor")} className="campo text-sm">
                <option value="">Cualquiera</option>
                {proveedores.map((c) => <option key={c}>{c}</option>)}
              </select>
            </Campo>
            <Campo etiqueta="Texto (nombre, código…)">
              <input value={filtro.texto} onChange={cambiarFiltro("texto")} placeholder="Ej.: pastilla" className="campo text-sm" maxLength={100} />
            </Campo>
          </div>

          <div className="mt-3 flex flex-wrap items-end gap-3">
            <Campo etiqueta="Qué hacer">
              <select value={accion} onChange={(e) => { setAccion(e.target.value); limpiar(); }} className="campo text-sm">
                {ACCIONES_ESTADO.map((a) => <option key={a.valor} value={a.valor}>{a.texto}</option>)}
              </select>
            </Campo>
            {esVenta && (
              <Campo etiqueta="Sobre">
                <select value={estado} onChange={(e) => { setEstado(e.target.value); limpiar(); }} className="campo text-sm">
                  <option value="activos">Productos visibles en la tienda</option>
                  <option value="todos">Visibles y ocultos</option>
                </select>
              </Campo>
            )}
            <button type="button" onClick={() => enviar(true)} disabled={trabajando} className="btn btn-secundario">
              {trabajando && !previa ? "Calculando…" : "Vista previa"}
            </button>
          </div>
          {avisoCategoria && (
            <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
              Aceites y neumáticos son siempre sólo de consulta: no se habilitan para el carrito (se saltean).
            </p>
          )}
          {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}

          {previa && (
            <div className="mt-4 rounded-lg border border-slate-200">
              <p className="border-b border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">
                {resumenEstadoMasivo(previa)}
                {previa.afectados > previa.vista_previa.length && <> Se muestran los primeros {previa.vista_previa.length}.</>}
              </p>
              {previa.aviso_solo_consulta && (
                <p className="border-b border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">{previa.aviso_solo_consulta}</p>
              )}
              {previa.vista_previa.length > 0 && (
                <div className="max-h-72 overflow-auto">
                  <table className="min-w-full text-xs">
                    <thead className="sticky top-0 bg-white text-left text-slate-500">
                      <tr><th className="px-3 py-1.5">Código</th><th className="px-3 py-1.5">Producto</th><th className="px-3 py-1.5">Categoría / rubro</th><th className="px-3 py-1.5">Marca</th><th className="px-3 py-1.5">Ahora</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {previa.vista_previa.map((p) => (
                        <tr key={p.codigo}>
                          <td className="px-3 py-1.5 font-mono">{p.codigo}</td>
                          <td className="px-3 py-1.5">{p.nombre}</td>
                          <td className="px-3 py-1.5">{p.categoria}{p.tipo ? ` · ${p.tipo}` : ""}</td>
                          <td className="px-3 py-1.5">{p.marca || "—"}</td>
                          <td className="px-3 py-1.5">
                            {p.activo === false ? "Oculto" : "Visible"} · {p.venta_habilitada === false || p.solo_consulta ? "sólo consulta" : "venta habilitada"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {previa.afectados > 0 && (
                <div className="flex flex-wrap items-end gap-3 border-t border-slate-200 p-3">
                  <Campo etiqueta="Motivo (obligatorio, queda en Auditoría)">
                    <input value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={500} placeholder="Ej.: lista Icepar revisada" className="campo w-72 max-w-full text-sm" />
                  </Campo>
                  <button type="button" onClick={() => enviar(false)} disabled={trabajando} className="btn btn-primario">
                    {trabajando ? "Aplicando…" : "Aplicar"}
                  </button>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}

function Campo({ etiqueta, children }) {
  return (
    <label className="grid gap-1 text-xs font-medium text-slate-600">
      {etiqueta}
      {children}
    </label>
  );
}

// ---------------------------------------------------------------------------
// Edición de un artículo + su precio (base × coeficiente).
// ---------------------------------------------------------------------------
function EditarProducto({ producto, categorias, onCerrar, onGuardado }) {
  const [datos, setDatos] = useState({
    nombre: producto.nombre || "",
    sku: producto.sku || "",
    marca: producto.marca || "",
    proveedor: producto.proveedor || "",
    categoria: producto.categoria || "",
    tipo: producto.tipo || "",
    modelo: producto.modelo || "",
    descripcion: producto.descripcion || "",
    imagen: producto.imagen || "",
    stock: String(producto.stock ?? 0),
    precio_mayorista: producto.precio_mayorista == null ? "" : String(producto.precio_mayorista),
    destacado: Boolean(producto.destacado),
    a_pedido: Boolean(producto.a_pedido),
    venta_habilitada: producto.venta_habilitada !== false,
    plazo_entrega: producto.plazo_entrega || "",
  });
  const [base, setBase] = useState(baseDe(producto) == null ? "" : String(baseDe(producto)));
  const [coeficiente, setCoeficiente] = useState(String(coefDe(producto)));
  const [redondeo, setRedondeo] = useState("peso");
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState("");

  const precioNuevo = calcularPrecio(Number(base.replace(",", ".")), Number(coeficiente.replace(",", ".")), redondeo);
  const cambia = (clave) => (e) => setDatos((d) => ({ ...d, [clave]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));

  async function guardar(evento) {
    evento.preventDefault();
    setError("");
    const stock = Number(datos.stock);
    if (!datos.nombre.trim() || !datos.categoria.trim() || !Number.isInteger(stock) || stock < 0) {
      setError("Revisá nombre, categoría y stock (entero, 0 o más).");
      return;
    }
    setGuardando(true);
    const cambios = {
      ...datos,
      stock,
      precio_mayorista: datos.precio_mayorista === "" ? null : Number(datos.precio_mayorista),
    };
    let resultado = await pedidoAdmin(`/productos/${encodeURIComponent(producto.codigo)}`, { method: "PATCH", body: JSON.stringify(cambios) });

    // Backend viejo (sin PATCH): se usa PUT con el producto completo.
    if (!resultado.ok && faltaEnServidor(resultado.status)) {
      const completo = {
        codigo: producto.codigo,
        sku: datos.sku.trim() || producto.codigo,
        nombre: datos.nombre.trim(),
        marca: datos.marca.trim(),
        proveedor: datos.proveedor.trim(),
        categoria: datos.categoria.trim(),
        descripcion: datos.descripcion,
        precio: Number(producto.precio ?? 0),
        precio_mayorista: cambios.precio_mayorista,
        stock,
        imagen: datos.imagen.trim(),
        destacado: datos.destacado,
        a_pedido: datos.a_pedido,
        venta_habilitada: datos.venta_habilitada,
      };
      resultado = await pedidoAdmin(`/productos/${encodeURIComponent(producto.codigo)}`, { method: "PUT", body: JSON.stringify(completo) });
    }
    if (!resultado.ok) {
      setGuardando(false);
      setError(mensajeError(resultado, "No se pudo guardar el producto."));
      return;
    }

    // Precio: sólo si cambió la base o el coeficiente.
    const baseNum = Number(base.replace(",", "."));
    const coefNum = Number(coeficiente.replace(",", "."));
    const cambioPrecio = base !== "" && (baseNum !== Number(baseDe(producto)) || coefNum !== coefDe(producto));
    if (cambioPrecio) {
      const r = await pedidoAdmin(`/productos/${encodeURIComponent(producto.codigo)}/precio`, {
        method: "PATCH",
        body: JSON.stringify({ precio_base: baseNum, coeficiente: coefNum, redondeo }),
      });
      if (!r.ok) {
        setGuardando(false);
        setError(faltaEnServidor(r.status)
          ? "Los datos se guardaron, pero el servidor todavía no tiene la función de precio base × coeficiente (falta redesplegar el backend)."
          : mensajeError(r, "Los datos se guardaron, pero no se pudo actualizar el precio."));
        return;
      }
    }
    setGuardando(false);
    onGuardado(`Se guardó "${datos.nombre.trim()}".`);
  }

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="titulo-editar" className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/40 p-4">
      <form onSubmit={guardar} className="tarjeta my-6 w-full max-w-3xl p-5 shadow-xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="titulo-editar" className="text-lg font-bold text-slate-900">Editar producto</h2>
            <p className="text-xs text-slate-500">Código <span className="font-mono">{producto.codigo}</span> (no se puede cambiar)</p>
          </div>
          <button type="button" onClick={onCerrar} className="btn btn-fantasma btn-sm" aria-label="Cerrar">✕</button>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <Campo etiqueta="Nombre"><input value={datos.nombre} onChange={cambia("nombre")} className="campo text-sm" required /></Campo>
          <Campo etiqueta="SKU / código visible"><input value={datos.sku} onChange={cambia("sku")} className="campo text-sm" /></Campo>
          <Campo etiqueta="Marca"><input value={datos.marca} onChange={cambia("marca")} className="campo text-sm" placeholder="Ej.: EMTOP" /></Campo>
          <Campo etiqueta="Proveedor"><input value={datos.proveedor} onChange={cambia("proveedor")} className="campo text-sm" /></Campo>
          <Campo etiqueta="Categoría / rubro">
            <input list="lista-categorias" value={datos.categoria} onChange={cambia("categoria")} className="campo text-sm" required />
            <datalist id="lista-categorias">{categorias.map((c) => <option key={c} value={c} />)}</datalist>
          </Campo>
          <Campo etiqueta="Tipo (opcional)"><input value={datos.tipo} onChange={cambia("tipo")} className="campo text-sm" placeholder="Ej.: Auto, Camioneta, Moto" /></Campo>
          <Campo etiqueta="Modelo del fabricante (opcional)"><input value={datos.modelo} onChange={cambia("modelo")} className="campo text-sm" placeholder="Ej.: EBPK20011 (une el mismo artículo de distintos proveedores)" /></Campo>
          <Campo etiqueta="Stock"><input type="number" min="0" step="1" value={datos.stock} onChange={cambia("stock")} className="campo text-sm" /></Campo>
          <Campo etiqueta="Precio mayorista B2B (vacío = igual al minorista)"><input type="number" min="0" step="0.01" value={datos.precio_mayorista} onChange={cambia("precio_mayorista")} className="campo text-sm" /></Campo>
          <div className="flex items-end gap-3 sm:col-span-2">
            <div className="relative h-16 w-16 shrink-0 overflow-hidden rounded-lg border border-slate-200 bg-white">
              <ImagenProducto src={datos.imagen} alt={datos.nombre} categoria={datos.categoria} sizes="64px" padding="p-1" />
            </div>
            <div className="min-w-0 flex-1"><Campo etiqueta="URL de la imagen (vacía = imagen R.A.P.E.L)"><input value={datos.imagen} onChange={cambia("imagen")} className="campo text-sm" /></Campo></div>
          </div>
          <div className="sm:col-span-2"><Campo etiqueta="Descripción"><textarea rows={3} value={datos.descripcion} onChange={cambia("descripcion")} className="campo text-sm" /></Campo></div>
        </div>

        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-700">
          <label className="flex items-center gap-2"><input type="checkbox" checked={datos.venta_habilitada} onChange={cambia("venta_habilitada")} className="h-4 w-4 accent-[#243f8c]" /> Venta habilitada (si no, solo consulta)</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={datos.a_pedido} onChange={cambia("a_pedido")} className="h-4 w-4 accent-[#243f8c]" /> Se vende sin stock (lo pedimos al proveedor)</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={datos.destacado} onChange={cambia("destacado")} className="h-4 w-4 accent-[#243f8c]" /> Destacado en el inicio</label>
        </div>

        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Campo etiqueta="Plazo de entrega de este producto (sin stock propio)">
            <select value={datos.plazo_entrega} onChange={cambia("plazo_entrega")} className="campo text-sm">
              {PLAZOS_PRODUCTO.map((p) => <option key={p.valor} value={p.valor}>{p.texto}</option>)}
            </select>
          </Campo>
          <p className="self-end pb-2 text-xs text-slate-500">
            Ej.: lubricantes de Castelli que están en Tandil → «En Tandil: entrega inmediata». Con stock propio siempre es entrega inmediata. Los plazos de cada proveedor se editan en Proveedores.
          </p>
        </div>

        <fieldset className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <legend className="px-1 text-sm font-semibold text-slate-800">Precio al público</legend>
          <div className="grid gap-3 sm:grid-cols-4">
            <Campo etiqueta="Precio base (ej.: sugerido Impotools + IVA)"><input inputMode="decimal" value={base} onChange={(e) => setBase(e.target.value)} className="campo text-sm" /></Campo>
            <Campo etiqueta="Coeficiente (1 = sin margen)"><input inputMode="decimal" value={coeficiente} onChange={(e) => setCoeficiente(e.target.value)} className="campo text-sm" /></Campo>
            <Campo etiqueta="Redondeo">
              <select value={redondeo} onChange={(e) => setRedondeo(e.target.value)} className="campo text-sm">
                {REDONDEOS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
              </select>
            </Campo>
            <div className="grid gap-1 text-xs font-medium text-slate-600">
              Precio resultante
              <p className="flex min-h-10 items-center text-lg font-bold text-slate-900">{precioNuevo == null || base === "" ? "—" : formatearPrecio(precioNuevo)}</p>
            </div>
          </div>
          <p className="mt-2 text-xs text-slate-500">
            Precio actual: {producto.precio == null ? "sin precio" : formatearPrecio(producto.precio)}. Coeficiente 1,30 = 30 % sobre la base.
          </p>
        </fieldset>

        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}

        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={onCerrar} className="btn btn-fantasma">Cancelar</button>
          <button type="submit" disabled={guardando} className="btn btn-primario">{guardando ? "Guardando…" : "Guardar cambios"}</button>
        </div>
      </form>
    </div>
  );
}
