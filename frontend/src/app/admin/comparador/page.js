"use client";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { pedidoAdmin } from "../../../lib/admin";
import { fechaHora, pesos, porcentaje } from "../../../lib/etapa2.mjs";
import { rutaSugerencias } from "../../../lib/paginacion.mjs";
import { AvisoAdmin, EncabezadoAdmin, Tarjeta, errorAdmin, useCargaAdmin } from "../../../components/PanelAdmin";

const OFERTA_VACIA = { proveedor_id: "", sku_proveedor: "", costo: "", precio: "", stock: "", disponibilidad: "DESCONOCIDO", link: "", nota: "" };
const DISPONIBILIDAD = { DISPONIBLE: "Disponible", SIN_STOCK: "Sin stock", CONSULTAR: "Consultar", DESCONOCIDO: "Sin dato" };

export default function ComparadorPage() {
  return (
    <Suspense fallback={<main className="mx-auto max-w-7xl px-4 py-6 text-sm text-slate-500">Cargando…</main>}>
      <Comparador />
    </Suspense>
  );
}

function numeroONulo(valor) {
  return valor === "" || valor === null || valor === undefined ? null : Number(valor);
}

function Comparador() {
  const router = useRouter();
  const parametros = useSearchParams();
  const codigo = parametros.get("codigo") || "";
  const [encontrados, setEncontrados] = useState({ termino: "", lista: [] });
  const [proveedores, setProveedores] = useState([]);
  const [datos, setDatos] = useState(null);
  const [sugerencias, setSugerencias] = useState([]);
  const [busqueda, setBusqueda] = useState("");
  const [oferta, setOferta] = useState(OFERTA_VACIA);
  const [editandoOferta, setEditandoOferta] = useState(null);
  const [vinculo, setVinculo] = useState({ maestro: "", equivalente: "" });
  const [aviso, setAviso] = useState(null);

  const cargar = useCallback(async () => {
    const [pr, s] = await Promise.all([
      pedidoAdmin("/proveedores/"),
      pedidoAdmin("/catalogo/sugerencias-maestro"),
    ]);
    if (pr.ok && Array.isArray(pr.datos)) setProveedores(pr.datos.filter((x) => x.activo !== false));
    setSugerencias(s.ok && Array.isArray(s.datos) ? s.datos : []);
    if (codigo) {
      const c = await pedidoAdmin(`/catalogo/productos/${encodeURIComponent(codigo)}/comparador`);
      if (c.ok) setDatos(c.datos);
      else {
        setDatos(null);
        setAviso({ tipo: "error", texto: errorAdmin(c, "No se pudo cargar el comparador.") });
      }
    } else {
      setDatos(null);
    }
  }, [codigo]);
  useCargaAdmin(cargar);

  // Búsqueda en el servidor (código, SKU, nombre, marca, modelo), con espera al tipear.
  useEffect(() => {
    const ruta = rutaSugerencias(busqueda, 12, "todos");
    if (!ruta) return undefined;
    let activo = true;
    const id = window.setTimeout(async () => {
      const r = await pedidoAdmin(ruta);
      if (activo) setEncontrados({ termino: busqueda, lista: r.ok && Array.isArray(r.datos?.items) ? r.datos.items : [] });
    }, 300);
    return () => {
      activo = false;
      window.clearTimeout(id);
    };
  }, [busqueda]);
  const resultados = busqueda.trim().length >= 2 && encontrados.termino === busqueda ? encontrados.lista : [];

  const elegir = (c) => {
    setBusqueda("");
    router.push(`/admin/comparador?codigo=${encodeURIComponent(c)}`);
  };

  async function accion(ruta, opciones, ok) {
    const r = await pedidoAdmin(ruta, opciones);
    setAviso(r.ok ? { tipo: "ok", texto: ok } : { tipo: "error", texto: errorAdmin(r, "No se pudo completar.") });
    if (r.ok) await cargar();
    return r.ok;
  }

  async function guardarOferta(e) {
    e.preventDefault();
    const cuerpo = {
      sku_proveedor: oferta.sku_proveedor,
      costo: numeroONulo(oferta.costo),
      precio: numeroONulo(oferta.precio),
      stock: numeroONulo(oferta.stock),
      disponibilidad: oferta.disponibilidad,
      link: oferta.link,
      nota: oferta.nota,
    };
    const ok = editandoOferta
      ? await accion(`/catalogo/ofertas/${editandoOferta}`, { method: "PATCH", body: JSON.stringify(cuerpo) }, "Oferta actualizada.")
      : await accion("/catalogo/ofertas", { method: "POST", body: JSON.stringify({ ...cuerpo, producto_codigo: codigo, proveedor_id: oferta.proveedor_id }) }, "Oferta agregada.");
    if (ok) {
      setOferta(OFERTA_VACIA);
      setEditandoOferta(null);
    }
  }

  const campo = (clave) => (e) => setOferta({ ...oferta, [clave]: e.target.value });
  const producto = datos?.producto;
  const resumen = datos?.resumen;

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <EncabezadoAdmin
        titulo="Comparador de proveedores"
        descripcion="Ofertas de cada proveedor por producto, el mismo artículo cargado desde distintos proveedores (producto maestro) y equivalentes técnicos de otras marcas. Se resalta la opción más barata (por costo; si falta, por precio del proveedor)."
      />
      <AvisoAdmin aviso={aviso} />

      <div className="relative mt-4 max-w-xl">
        <label className="block text-sm font-medium text-slate-700">Buscar producto
          <input value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder="Código, nombre, marca o modelo" className="campo mt-1 w-full" />
        </label>
        {resultados.length > 0 && (
          <ul className="absolute z-10 mt-1 w-full overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg">
            {resultados.map((p) => (
              <li key={p.codigo}>
                <button type="button" onClick={() => elegir(p.codigo)} className="block w-full px-3 py-2 text-left text-sm hover:bg-slate-50">
                  <span className="font-mono text-xs text-slate-500">{p.codigo}</span> {p.nombre} <span className="text-slate-400">{p.marca}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {!codigo && (
        <section className="tarjeta mt-6 p-4">
          <h2 className="font-bold text-slate-900">Posibles duplicados (misma marca + modelo)</h2>
          <p className="text-sm text-slate-500">Productos con la misma marca y modelo que todavía no están unidos a un producto maestro. Cargá el campo &quot;modelo&quot; en los productos para que aparezcan.</p>
          {sugerencias.length ? (
            <ul className="mt-3 space-y-2 text-sm">
              {sugerencias.map((g) => (
                <li key={`${g.marca}-${g.modelo}`} className="rounded-lg border border-slate-200 p-2">
                  <strong>{g.marca} {g.modelo}</strong>:{" "}
                  {g.productos.map((p) => (
                    <button key={p.codigo} type="button" onClick={() => elegir(p.codigo)} className="mr-2 text-[#28499a] underline">{p.codigo}{p.proveedor ? ` (${p.proveedor})` : ""}</button>
                  ))}
                </li>
              ))}
            </ul>
          ) : <p className="mt-2 text-sm text-slate-500">No hay sugerencias.</p>}
        </section>
      )}

      {producto && (
        <>
          <section className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Tarjeta etiqueta="Producto" valor={producto.codigo} detalle={`${producto.nombre} · ${producto.marca || "sin marca"}${producto.modelo ? ` · ${producto.modelo}` : ""}`} />
            <Tarjeta etiqueta="Precio publicado" valor={producto.venta_habilitada === false ? "Solo consulta" : pesos(producto.precio)} detalle={`Base ${pesos(producto.precio_base)} × ${producto.coeficiente ?? 1}`} />
            <Tarjeta etiqueta="Costo más bajo" valor={pesos(resumen?.costo_minimo)} detalle={`${resumen?.cantidad_ofertas || 0} oferta(s)`} destacado />
            <Tarjeta etiqueta="Ahorro posible entre proveedores" valor={pesos(resumen?.ahorro_posible)} detalle={resumen?.mas_barato_es_equivalente ? "Hay un equivalente técnico más barato" : ""} />
          </section>

          <section className="tarjeta mt-6 overflow-x-auto p-4">
            <h2 className="font-bold text-slate-900">Ofertas de proveedores</h2>
            {datos.ofertas.length ? (
              <table className="mt-3 w-full min-w-[820px] text-sm">
                <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500"><th className="py-2">Proveedor</th><th>Producto</th><th>SKU</th><th className="text-right">Costo</th><th className="text-right">Precio prov.</th><th className="text-right">Stock</th><th>Disponibilidad</th><th>Actualizado</th><th></th></tr></thead>
                <tbody>
                  {datos.ofertas.map((o) => (
                    <tr key={o._id} className={`border-b border-slate-100 ${o.mas_barata ? "bg-emerald-50" : ""}`}>
                      <td className="py-1.5 font-medium">{o.proveedor_nombre}{o.mas_barata && <span className="ml-2 rounded bg-emerald-600 px-1.5 py-0.5 text-[10px] font-bold text-white">MÁS BARATA</span>}</td>
                      <td className="font-mono text-xs">{o.producto_codigo}</td>
                      <td>{o.link ? <a href={o.link} target="_blank" rel="noreferrer" className="text-[#28499a] underline">{o.sku_proveedor || "ver"}</a> : o.sku_proveedor || "—"}</td>
                      <td className="text-right">{pesos(o.costo)}</td>
                      <td className="text-right">{pesos(o.precio)}{o.diferencia_vs_mas_barata_pct ? <span className="block text-[11px] text-red-700">+{porcentaje(o.diferencia_vs_mas_barata_pct)}</span> : null}</td>
                      <td className="text-right">{o.stock ?? "—"}</td>
                      <td>{DISPONIBILIDAD[o.disponibilidad] || o.disponibilidad}{o.sync?.diferencia_pendiente ? <span className="block text-[11px] text-amber-700">Precio cambió {porcentaje(o.sync.diferencia_pct)}</span> : null}</td>
                      <td className="text-xs text-slate-500">{fechaHora(o.actualizado_en)}{o.origen_actualizacion === "sincronizacion" ? " (auto)" : ""}</td>
                      <td className="space-x-1 whitespace-nowrap text-right">
                        <button type="button" className="btn btn-fantasma btn-sm" onClick={() => { setEditandoOferta(o._id); setOferta({ ...OFERTA_VACIA, ...o, costo: o.costo ?? "", precio: o.precio ?? "", stock: o.stock ?? "" }); }}>Editar</button>
                        <button type="button" className="btn btn-fantasma btn-sm" onClick={() => window.confirm("¿Quitar esta oferta?") && accion(`/catalogo/ofertas/${o._id}`, { method: "DELETE" }, "Oferta quitada.")}>Quitar</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="mt-2 text-sm text-slate-500">Este producto todavía no tiene ofertas de proveedores.</p>}

            <form onSubmit={guardarOferta} className="mt-4 grid gap-2 rounded-lg border border-slate-200 p-3 sm:grid-cols-4" aria-label="Oferta de proveedor">
              <p className="text-sm font-semibold sm:col-span-4">{editandoOferta ? "Editar oferta" : "Agregar oferta"}</p>
              {!editandoOferta && (
                <label className="text-xs text-slate-600">Proveedor *
                  <select required value={oferta.proveedor_id} onChange={campo("proveedor_id")} className="campo mt-1 w-full text-sm">
                    <option value="">Elegí…</option>
                    {proveedores.map((p) => <option key={p._id} value={p._id}>{p.empresa}</option>)}
                  </select>
                </label>
              )}
              <label className="text-xs text-slate-600">SKU del proveedor<input value={oferta.sku_proveedor} onChange={campo("sku_proveedor")} className="campo mt-1 w-full text-sm" /></label>
              <label className="text-xs text-slate-600">Costo (lo que pagás)<input type="number" min="0" step="0.01" value={oferta.costo} onChange={campo("costo")} className="campo mt-1 w-full text-sm" /></label>
              <label className="text-xs text-slate-600">Precio de lista del proveedor<input type="number" min="0" step="0.01" value={oferta.precio} onChange={campo("precio")} className="campo mt-1 w-full text-sm" /></label>
              <label className="text-xs text-slate-600">Stock<input type="number" min="0" step="1" value={oferta.stock} onChange={campo("stock")} className="campo mt-1 w-full text-sm" /></label>
              <label className="text-xs text-slate-600">Disponibilidad
                <select value={oferta.disponibilidad} onChange={campo("disponibilidad")} className="campo mt-1 w-full text-sm">
                  {Object.entries(DISPONIBILIDAD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              <label className="text-xs text-slate-600 sm:col-span-2">Link (ficha del proveedor)<input type="url" value={oferta.link} onChange={campo("link")} placeholder="https://www.impotools.com.ar/ecommerce/…" className="campo mt-1 w-full text-sm" /></label>
              <div className="flex items-end gap-2 sm:col-span-4">
                <button type="submit" className="btn btn-primario btn-sm">{editandoOferta ? "Guardar" : "Agregar"}</button>
                {editandoOferta && <button type="button" className="btn btn-fantasma btn-sm" onClick={() => { setEditandoOferta(null); setOferta(OFERTA_VACIA); }}>Cancelar</button>}
              </div>
            </form>
          </section>

          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <section className="tarjeta p-4">
              <h2 className="font-bold text-slate-900">Mismo artículo, otro proveedor</h2>
              <p className="text-sm text-slate-500">Productos de la misma marca y modelo unidos a un producto maestro. Las ofertas de todos se comparan juntas.</p>
              <ul className="mt-2 text-sm">
                {datos.grupo.map((p) => (
                  <li key={p.codigo} className="flex items-center justify-between border-b border-slate-100 py-1.5">
                    <span><span className="font-mono text-xs">{p.codigo}</span> {p.nombre} {p.codigo === datos.maestro_codigo && <span className="ml-1 rounded bg-blue-100 px-1.5 text-[10px] font-bold text-blue-800">MAESTRO</span>}</span>
                    {p.maestro_codigo && <button type="button" className="btn btn-fantasma btn-sm" onClick={() => accion(`/catalogo/productos/${encodeURIComponent(p.codigo)}/maestro`, { method: "DELETE" }, "Desvinculado.")}>Desvincular</button>}
                  </li>
                ))}
              </ul>
              <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); accion(`/catalogo/productos/${encodeURIComponent(codigo)}/maestro`, { method: "POST", body: JSON.stringify({ maestro_codigo: vinculo.maestro.trim() }) }, "Vinculado al producto maestro."); }}>
                <input value={vinculo.maestro} onChange={(e) => setVinculo({ ...vinculo, maestro: e.target.value })} placeholder="Código del producto maestro" required className="campo flex-1 text-sm" />
                <button type="submit" className="btn btn-secundario btn-sm">Unir a maestro</button>
              </form>
            </section>

            <section className="tarjeta p-4">
              <h2 className="font-bold text-slate-900">Equivalentes técnicos (otra marca)</h2>
              <p className="text-sm text-slate-500">Productos con las mismas especificaciones. Se vinculan a mano y se comparan por su mejor costo.</p>
              {datos.equivalentes.length ? (
                <ul className="mt-2 text-sm">
                  {datos.equivalentes.map((p) => (
                    <li key={p.codigo} className={`flex items-center justify-between border-b border-slate-100 py-1.5 ${p.mas_barato ? "bg-emerald-50" : ""}`}>
                      <span>
                        <button type="button" className="font-mono text-xs text-[#28499a] underline" onClick={() => elegir(p.codigo)}>{p.codigo}</button> {p.nombre} <span className="text-slate-400">{p.marca}</span>
                        <span className="block text-xs text-slate-500">Mejor oferta: {p.mejor_oferta ? `${pesos(p.mejor_oferta.costo ?? p.mejor_oferta.precio)} (${p.mejor_oferta.proveedor_nombre})` : "sin ofertas"}{p.mas_barato ? " · MÁS BARATO" : ""}</span>
                      </span>
                      <button type="button" className="btn btn-fantasma btn-sm" onClick={() => accion(`/catalogo/productos/${encodeURIComponent(codigo)}/equivalentes/${encodeURIComponent(p.codigo)}`, { method: "DELETE" }, "Equivalente quitado.")}>Quitar</button>
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-2 text-sm text-slate-500">Sin equivalentes vinculados.</p>}
              <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); accion(`/catalogo/productos/${encodeURIComponent(codigo)}/equivalentes`, { method: "POST", body: JSON.stringify({ codigo: vinculo.equivalente.trim() }) }, "Equivalente vinculado."); }}>
                <input value={vinculo.equivalente} onChange={(e) => setVinculo({ ...vinculo, equivalente: e.target.value })} placeholder="Código del equivalente" required className="campo flex-1 text-sm" />
                <button type="submit" className="btn btn-secundario btn-sm">Vincular</button>
              </form>
            </section>
          </div>
        </>
      )}
    </main>
  );
}
