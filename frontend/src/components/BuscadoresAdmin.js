"use client";
import Autocompletar from "./Autocompletar";
import { faltaEnServidor, pedidoAdmin } from "../lib/admin";
import {
  MAXIMO_SUGERENCIAS,
  codigoVisible,
  disponibilidadCorta,
  esSoloConsulta,
  filtrarClientes,
  filtrarNombres,
  itemsDeRespuesta,
  ordenarProductos,
  rutaListadoAdminSugerencias,
  rutaSugerenciasAdmin,
} from "../lib/autocompletar.mjs";
import { formatearPrecio } from "../lib/tienda.mjs";

// ---------------------------------------------------------------------------
// Productos del catálogo (~30.000): se buscan en el servidor.
// ---------------------------------------------------------------------------

// Si el backend publicado todavía no tiene /productos/admin/sugerencias, se usa
// /productos/admin/listado (ya publicado) y no se vuelve a probar en la sesión.
let usarListado = false;

export async function buscarProductosAdmin(texto, signal, { limite = MAXIMO_SUGERENCIAS, estado = "activos" } = {}) {
  if (!usarListado) {
    const r = await pedidoAdmin(rutaSugerenciasAdmin(texto, { limite, estado }), { signal });
    if (signal?.aborted) return [];
    if (r.ok) return ordenarProductos(itemsDeRespuesta(r.datos), texto, limite);
    if (!faltaEnServidor(r.status)) throw new Error(r.datos?.detail || "No se pudo buscar.");
    usarListado = true;
  }
  const r = await pedidoAdmin(rutaListadoAdminSugerencias(texto, { limite: Math.min(30, limite * 3), estado }), { signal });
  if (signal?.aborted) return [];
  if (!r.ok) throw new Error(r.datos?.detail || "No se pudo buscar.");
  return ordenarProductos(itemsDeRespuesta(r.datos), texto, limite);
}

export function FilaProducto({ producto }) {
  const disp = disponibilidadCorta(producto);
  const colorDisp = {
    stock: "bg-green-50 text-green-700",
    pedido: "bg-sky-50 text-sky-700",
    consulta: "bg-amber-50 text-amber-800",
    sin: "bg-slate-100 text-slate-500",
  }[disp.tipo];
  const precio = producto.precio == null || producto.precio === "" ? null : Number(producto.precio);
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="truncate font-medium text-slate-800">{producto.nombre || "Sin nombre"}</p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-slate-500">
          <span className="font-mono text-slate-600">{codigoVisible(producto) || "s/código"}</span>
          {producto.sku && producto.codigo && producto.sku !== producto.codigo && <span className="font-mono text-slate-400">int. {producto.codigo}</span>}
          {producto.marca && producto.marca !== "string" && <span className="uppercase">{producto.marca}</span>}
          {producto.activo === false && <span className="rounded bg-red-50 px-1 text-red-700">inactivo</span>}
        </p>
      </div>
      <div className="shrink-0 text-right">
        <p className="text-sm font-semibold text-slate-900">{Number.isFinite(precio) ? formatearPrecio(precio) : "Sin precio"}</p>
        <span className={`mt-0.5 inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold ${colorDisp}`}>
          {esSoloConsulta(producto) && Number.isFinite(precio) ? "Solo consulta" : disp.texto}
        </span>
      </div>
    </div>
  );
}

// Buscador de productos para formularios del panel. Por defecto se vacía al
// elegir (agregar a una lista); con `textoAlElegir` deja el texto que se quiera.
export function BuscadorProducto({
  alElegir,
  estado = "activos",
  limite = MAXIMO_SUGERENCIAS,
  placeholder = "Código, SKU, nombre o marca",
  limpiarAlElegir = true,
  ...resto
}) {
  return (
    <Autocompletar
      buscar={(texto, signal) => buscarProductosAdmin(texto, signal, { limite, estado })}
      alElegir={alElegir}
      renderItem={(p) => <FilaProducto producto={p} />}
      claveItem={(p, i) => p._id || p.codigo || i}
      placeholder={placeholder}
      limpiarAlElegir={limpiarAlElegir}
      textoVacio="Ningún producto coincide"
      {...resto}
    />
  );
}

// ---------------------------------------------------------------------------
// Clientes: GET /clientes/ (ya publicado), una sola vez por sesión de página.
// ---------------------------------------------------------------------------

let clientesCache = null;

async function listaClientes() {
  if (!clientesCache) {
    clientesCache = pedidoAdmin("/clientes/").then((r) => {
      if (!r.ok || !Array.isArray(r.datos)) {
        clientesCache = null;
        throw new Error(r.datos?.detail || "No se pudieron cargar los clientes.");
      }
      return r.datos;
    });
  }
  return clientesCache;
}

export function olvidarClientes() {
  clientesCache = null;
}

export function BuscadorCliente({ alElegir, placeholder = "Nombre, email, CUIT o teléfono", ...resto }) {
  return (
    <Autocompletar
      buscar={async (texto) => filtrarClientes(await listaClientes(), texto)}
      alElegir={alElegir}
      claveItem={(c, i) => c._id || c.email || i}
      renderItem={(c) => (
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-800">
            {c.empresa ? `${c.empresa} · ` : ""}{c.nombre || c.email}
            {c.tipo === "B2B" && <span className="ml-2 rounded bg-sky-100 px-1.5 text-[10px] font-bold text-sky-800">B2B</span>}
          </p>
          <p className="truncate text-xs text-slate-500">{[c.email, c.cuit, c.telefono].filter(Boolean).join(" · ")}</p>
        </div>
      )}
      placeholder={placeholder}
      textoVacio="Ningún cliente coincide (podés escribirlo igual)"
      {...resto}
    />
  );
}

// ---------------------------------------------------------------------------
// Proveedores: GET /proveedores/ + los proveedores que aparecen en el catálogo.
// ---------------------------------------------------------------------------

let proveedoresCache = null;

async function listaProveedores() {
  if (!proveedoresCache) {
    proveedoresCache = Promise.all([pedidoAdmin("/proveedores/"), pedidoAdmin("/productos/admin/opciones")]).then(([pr, op]) => {
      const nombres = [];
      if (pr.ok && Array.isArray(pr.datos)) nombres.push(...pr.datos.filter((x) => x.activo !== false).map((x) => x.empresa));
      if (op.ok && Array.isArray(op.datos?.proveedores)) nombres.push(...op.datos.proveedores);
      if (!nombres.length && !pr.ok && !op.ok) {
        proveedoresCache = null;
        throw new Error("No se pudieron cargar los proveedores.");
      }
      return nombres;
    });
  }
  return proveedoresCache;
}

export function BuscadorProveedor({ placeholder = "Nombre del proveedor", ...resto }) {
  return (
    <Autocompletar
      buscar={async (texto) => filtrarNombres(await listaProveedores(), texto)}
      textoAlElegir={(nombre) => nombre}
      claveItem={(n) => n}
      renderItem={(n) => <span className="text-slate-800">{n}</span>}
      placeholder={placeholder}
      minimo={1}
      textoVacio="Proveedor nuevo"
      {...resto}
    />
  );
}
