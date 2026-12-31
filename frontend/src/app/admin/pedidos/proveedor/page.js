"use client";
/* eslint-disable @next/next/no-img-element */
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { esAdminLocal, faltaEnServidor, mensajeError, pedidoAdmin } from "../../../../lib/admin";
import { useConfiguracionPublica } from "../../../../lib/configuracion";
import { formatearPrecio } from "../../../../lib/tienda.mjs";
import { BuscadorProveedor } from "../../../../components/BuscadoresAdmin";
import {
  agruparPorProveedor,
  armarSugerenciaLocal,
  costoOferta,
  cuerpoOrdenes,
  enlaceWhatsAppProveedor,
  guardarMarcaLocal,
  renglonesEditables,
  textoOrden,
} from "../../../../lib/pedidoProveedor.mjs";

function hoy() {
  return new Date().toLocaleDateString("es-AR", { day: "2-digit", month: "2-digit", year: "numeric" });
}

function numeroLegible(digitos) {
  const m = String(digitos).match(/^54(9)?(\d{3})(\d{3})(\d{4})$/);
  return m ? `+54 ${m[1] ? "9 " : ""}${m[2]} ${m[3]}-${m[4]}` : `+${digitos}`;
}

function textoDisponibilidad(oferta) {
  const d = String(oferta?.disponibilidad || "").toUpperCase();
  if (d === "SIN_STOCK" || (typeof oferta?.stock === "number" && oferta.stock <= 0)) return "sin stock";
  if (d === "DISPONIBLE") return "disponible";
  if (d === "CONSULTAR") return "consultar";
  return "";
}

function etiquetaOferta(oferta) {
  const costo = costoOferta(oferta);
  return [
    oferta.proveedor_nombre || "Proveedor",
    oferta.sku_proveedor ? `SKU ${oferta.sku_proveedor}` : "",
    costo ? formatearPrecio(costo) : "sin costo",
    textoDisponibilidad(oferta),
    oferta.desde_ficha ? "ficha del producto" : "",
  ].filter(Boolean).join(" · ");
}

// Sin backend nuevo: arma la sugerencia con los endpoints que ya existen.
async function sugerenciaLocal(pedidoId) {
  const rPedido = await pedidoAdmin(`/pedidos/${encodeURIComponent(pedidoId)}`);
  if (!rPedido.ok) throw new Error(mensajeError(rPedido, "No se pudo cargar el pedido."));
  const pedido = rPedido.datos;
  const codigos = [...new Set((pedido.items || []).map((i) => String(i.codigo || "")).filter(Boolean))];
  const [rProveedores, ...porCodigo] = await Promise.all([
    pedidoAdmin("/proveedores/"),
    ...codigos.map(async (codigo) => {
      const [rProducto, rOfertas] = await Promise.all([
        pedidoAdmin(`/productos/${encodeURIComponent(codigo)}`),
        pedidoAdmin(`/catalogo/ofertas?producto=${encodeURIComponent(codigo)}`),
      ]);
      return {
        codigo,
        producto: rProducto.ok ? rProducto.datos : null,
        ofertas: rOfertas.ok && Array.isArray(rOfertas.datos) ? rOfertas.datos : [],
      };
    }),
  ]);
  const productos = {};
  const ofertas = {};
  for (const fila of porCodigo) {
    productos[fila.codigo] = fila.producto;
    ofertas[fila.codigo] = fila.ofertas;
  }
  return armarSugerenciaLocal(pedido, productos, ofertas, rProveedores.ok && Array.isArray(rProveedores.datos) ? rProveedores.datos : []);
}

export default function PedirAProveedorPage() {
  return (
    <Suspense fallback={<main className="mx-auto max-w-7xl px-4 py-6 text-sm text-slate-500">Cargando…</main>}>
      <PedirAProveedor />
    </Suspense>
  );
}

function PedirAProveedor() {
  const router = useRouter();
  const parametros = useSearchParams();
  const pedidoId = parametros.get("pedido") || "";
  const configuracion = useConfiguracionPublica();

  const [cargando, setCargando] = useState(true);
  const [aviso, setAviso] = useState(null);
  const [info, setInfo] = useState(null);
  const [backendNuevo, setBackendNuevo] = useState(true);
  const [renglones, setRenglones] = useState([]);
  const [ordenesPrevias, setOrdenesPrevias] = useState([]);
  const [notaGeneral, setNotaGeneral] = useState("");
  const [conCostos, setConCostos] = useState(true);
  const [guardando, setGuardando] = useState(false);
  const [guardadas, setGuardadas] = useState(null); // { [clave]: numero }
  const [copiado, setCopiado] = useState("");

  useEffect(() => {
    if (!esAdminLocal()) {
      router.replace("/login");
      return undefined;
    }
    if (!pedidoId) {
      window.setTimeout(() => {
        setAviso({ tipo: "error", texto: "Falta el pedido. Entrá desde Pedidos → Pedir a proveedor." });
        setCargando(false);
      }, 0);
      return undefined;
    }
    let activo = true;
    (async () => {
      try {
        let sugerencia;
        const r = await pedidoAdmin(`/compras/pedido/${encodeURIComponent(pedidoId)}/sugerencia`);
        if (r.ok) {
          sugerencia = r.datos;
        } else if (faltaEnServidor(r.status) && r.datos?.detail !== "Pedido no encontrado") {
          sugerencia = await sugerenciaLocal(pedidoId);
          if (activo) setBackendNuevo(false);
        } else {
          throw new Error(mensajeError(r, "No se pudo armar la orden de compra."));
        }
        if (!activo) return;
        setInfo(sugerencia.pedido);
        setRenglones(renglonesEditables(sugerencia));
        setOrdenesPrevias(sugerencia.ordenes || []);
      } catch (error) {
        if (activo) setAviso({ tipo: "error", texto: error.message || "No se pudo armar la orden de compra." });
      } finally {
        if (activo) setCargando(false);
      }
    })();
    return () => {
      activo = false;
    };
  }, [pedidoId, router]);

  const grupos = useMemo(() => agruparPorProveedor(renglones), [renglones]);

  function cambiar(indice, cambios) {
    setGuardadas(null);
    setRenglones((lista) => lista.map((r, i) => (i === indice ? { ...r, ...cambios } : r)));
  }

  function elegirOferta(indice, valor) {
    const r = renglones[indice];
    const posicion = Number(valor);
    const oferta = posicion >= 0 ? r.ofertas[posicion] : null;
    cambiar(indice, { indice_oferta: posicion, costo: oferta ? costoOferta(oferta) : r.costo });
  }

  async function guardar() {
    if (!grupos.length) return;
    setGuardando(true);
    setAviso(null);
    const nombres = grupos.map((g) => g.proveedor);
    try {
      if (!backendNuevo) {
        guardarMarcaLocal(window.localStorage, pedidoId, nombres);
        setGuardadas({});
        setAviso({
          tipo: "aviso",
          texto: "Nota lista para imprimir y enviar. Quedó marcada en este navegador; para guardarla en Compras a proveedor hay que redesplegar el backend.",
        });
        return;
      }
      const r = await pedidoAdmin("/compras/ordenes", {
        method: "POST",
        body: JSON.stringify(cuerpoOrdenes(grupos, pedidoId, notaGeneral)),
      });
      if (!r.ok) {
        if (faltaEnServidor(r.status)) {
          setBackendNuevo(false);
          guardarMarcaLocal(window.localStorage, pedidoId, nombres);
          setGuardadas({});
          setAviso({ tipo: "aviso", texto: "El backend publicado todavía no guarda órdenes de compra. La nota igual se puede imprimir y mandar; quedó marcada en este navegador." });
          return;
        }
        throw new Error(mensajeError(r, "No se pudo guardar la orden de compra."));
      }
      const numeros = {};
      (r.datos.ordenes || []).forEach((orden, i) => {
        if (grupos[i]) numeros[grupos[i].clave] = orden.numero;
      });
      setGuardadas(numeros);
      setOrdenesPrevias((previas) => [...(r.datos.ordenes || []), ...previas]);
      setAviso({ tipo: "exito", texto: `Orden${grupos.length > 1 ? "es" : ""} de compra guardada${grupos.length > 1 ? "s" : ""}: ${Object.values(numeros).join(", ")}. No se sumó stock: se suma cuando la marques como recibida en Compras a proveedor.` });
    } catch (error) {
      setAviso({ tipo: "error", texto: error.message });
    } finally {
      setGuardando(false);
    }
  }

  async function copiar(grupo) {
    const texto = textoOrden(grupo, { numero: guardadas?.[grupo.clave] || "", notaGeneral, conCostos });
    try {
      await navigator.clipboard.writeText(texto);
      setCopiado(grupo.clave);
      window.setTimeout(() => setCopiado(""), 2000);
    } catch {
      window.prompt("Copiá el texto:", texto);
    }
  }

  const pedidoCorto = String(pedidoId).slice(-8).toUpperCase();

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 print:max-w-none print:p-0">
      <div className="no-imprimir flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link href={pedidoId ? `/admin/pedidos/${encodeURIComponent(pedidoId)}` : "/admin/pedidos"} className="text-sm text-[#243f8c] hover:underline">{pedidoId ? "← Volver al pedido" : "← Volver a pedidos"}</Link>
          <h1 className="mt-1 text-2xl font-bold text-slate-900">Pedir a proveedor</h1>
          <p className="mt-1 text-sm text-slate-500">
            Pedido #{pedidoId || "—"}{info?.cliente_email ? ` · ${info.cliente_email}` : ""}{info?.estado ? ` · ${String(info.estado).toLowerCase()}` : ""}.
            Revisá cantidades y proveedor, guardá la orden y mandala por WhatsApp o imprimila.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={guardar} disabled={guardando || !grupos.length} className="btn btn-primario">
            {guardando ? "Guardando…" : guardadas ? "Guardada ✓" : "Guardar orden de compra"}
          </button>
          <button type="button" onClick={() => window.print()} disabled={!grupos.length} className="btn btn-fantasma">Imprimir o guardar PDF</button>
        </div>
      </div>

      {!backendNuevo && !cargando && (
        <p className="no-imprimir mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Modo sin servidor actualizado: la orden se arma acá con los datos del pedido y de los proveedores. Se puede imprimir y mandar por WhatsApp; para guardarla en Compras a proveedor falta redesplegar el backend.
        </p>
      )}
      {aviso && (
        <p role={aviso.tipo === "error" ? "alert" : "status"} className={`no-imprimir mt-3 rounded-lg border px-3 py-2 text-sm ${aviso.tipo === "error" ? "border-red-200 bg-red-50 text-red-800" : aviso.tipo === "aviso" ? "border-amber-200 bg-amber-50 text-amber-900" : "border-green-200 bg-green-50 text-green-800"}`}>
          {aviso.texto}
        </p>
      )}

      {cargando ? (
        <p className="mt-6 text-sm text-slate-500">Armando la orden de compra…</p>
      ) : renglones.length > 0 && (
        <>
          <section className="no-imprimir tarjeta mt-5 overflow-x-auto p-0" aria-label="Productos a pedir">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-2">Pedir</th>
                  <th className="px-3 py-2">Producto</th>
                  <th className="px-3 py-2 text-right">Vendido</th>
                  <th className="px-3 py-2 text-right">Stock</th>
                  <th className="px-3 py-2">Cantidad</th>
                  <th className="px-3 py-2">Proveedor / oferta</th>
                  <th className="px-3 py-2">Costo unit.</th>
                  <th className="px-3 py-2 text-right">Subtotal</th>
                  <th className="px-3 py-2">Nota</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {renglones.map((r, i) => {
                  const costo = r.costo === null || r.costo === "" ? null : Number(r.costo);
                  return (
                    <tr key={`${r.codigo}-${i}`} className={r.incluido ? "" : "opacity-60"}>
                      <td className="px-3 py-2 align-top">
                        <input type="checkbox" checked={r.incluido} onChange={(e) => cambiar(i, { incluido: e.target.checked })} className="h-4 w-4 accent-[#243f8c]" aria-label={`Pedir ${r.nombre}`} />
                      </td>
                      <td className="px-3 py-2 align-top">
                        <p className="font-medium text-slate-900">{r.nombre || r.codigo}</p>
                        <p className="font-mono text-xs text-slate-500">{r.sku || r.codigo}</p>
                        {r.necesita_pedir ? (
                          <span className="mt-1 inline-flex rounded-full bg-amber-100 px-2 text-[11px] font-semibold text-amber-800">Falta stock{r.a_pedido ? " · a pedido" : ""}</span>
                        ) : (
                          <span className="mt-1 inline-flex rounded-full bg-slate-100 px-2 text-[11px] text-slate-600">{r.en_camino > 0 ? "Ya pedido" : "Hay stock"}</span>
                        )}
                        {!r.existe_producto && <span className="ml-1 mt-1 inline-flex rounded-full bg-red-50 px-2 text-[11px] text-red-700">No está en el catálogo</span>}
                      </td>
                      <td className="px-3 py-2 text-right align-top">{r.cantidad_pedido}</td>
                      <td className="px-3 py-2 text-right align-top">
                        {r.stock ?? "—"}
                        {r.en_camino > 0 && <p className="text-[11px] text-slate-500">+{r.en_camino} en camino</p>}
                      </td>
                      <td className="px-3 py-2 align-top">
                        <input type="number" min="1" step="1" value={r.cantidad} onChange={(e) => cambiar(i, { cantidad: Math.max(1, Math.trunc(Number(e.target.value) || 1)) })} className="campo min-h-0 w-20 py-1 text-sm" aria-label="Cantidad a pedir" />
                      </td>
                      <td className="px-3 py-2 align-top">
                        {r.ofertas.length > 0 ? (
                          <select value={r.indice_oferta} onChange={(e) => elegirOferta(i, e.target.value)} className="campo min-h-0 max-w-xs py-1 text-sm" aria-label="Proveedor y oferta">
                            {r.ofertas.map((o, j) => <option key={o.oferta_id || j} value={j}>{etiquetaOferta(o)}</option>)}
                            <option value={-1}>Otro proveedor…</option>
                          </select>
                        ) : null}
                        {(r.ofertas.length === 0 || r.indice_oferta < 0) && (
                          <div className="mt-1 max-w-xs"><BuscadorProveedor valor={r.proveedor_manual} alCambiar={(v) => cambiar(i, { proveedor_manual: v })} placeholder="Nombre del proveedor" className="campo min-h-0 w-full py-1 text-sm" aria-label="Proveedor" /></div>
                        )}
                        {r.ofertas.length === 0 && <p className="mt-1 text-[11px] text-slate-500">Sin ofertas de proveedor cargadas.</p>}
                      </td>
                      <td className="px-3 py-2 align-top">
                        <input type="number" min="0" step="0.01" value={r.costo ?? ""} onChange={(e) => cambiar(i, { costo: e.target.value === "" ? null : Math.max(0, Number(e.target.value) || 0) })} className="campo min-h-0 w-28 py-1 text-sm" aria-label="Costo unitario" />
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-right align-top">{costo === null ? "—" : formatearPrecio(costo * r.cantidad)}</td>
                      <td className="px-3 py-2 align-top">
                        <input value={r.nota} onChange={(e) => cambiar(i, { nota: e.target.value })} maxLength={300} placeholder="Opcional" className="campo min-h-0 w-36 py-1 text-sm" aria-label="Nota del renglón" />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>

          <section className="no-imprimir mt-4 grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
            <label className="grid gap-1 text-xs font-medium text-slate-600">
              Nota para el proveedor (sale en la nota y en el WhatsApp)
              <textarea rows={2} value={notaGeneral} maxLength={1000} onChange={(e) => { setNotaGeneral(e.target.value); setGuardadas(null); }} className="campo text-sm" placeholder="Ej.: retiro el lunes, facturar a R.A.P.E.L" />
            </label>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={conCostos} onChange={(e) => setConCostos(e.target.checked)} className="h-4 w-4 accent-[#243f8c]" />
              Mostrar costos en la nota y el mensaje
            </label>
          </section>

          {ordenesPrevias.length > 0 && (
            <section className="no-imprimir tarjeta mt-4 p-4 text-sm">
              <h2 className="font-semibold text-slate-900">Órdenes de compra de este pedido</h2>
              <ul className="mt-2 space-y-1 text-slate-700">
                {ordenesPrevias.map((o) => (
                  <li key={o._id}>
                    <span className="font-mono">{o.numero}</span> · {o.proveedor || "Proveedor"} · {String(o.estado || "").toLowerCase()} · {(o.items || []).map((i) => `${i.cantidad} x ${i.sku_proveedor || i.codigo}`).join(", ")}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {!grupos.length && <p className="no-imprimir mt-5 text-sm text-slate-500">Tildá al menos un producto para armar la nota.</p>}

          <div className="mt-6 space-y-6 print:space-y-0">
            {grupos.map((grupo, indiceGrupo) => {
              const numeroOrden = guardadas?.[grupo.clave] || "";
              const texto = textoOrden(grupo, { numero: numeroOrden, notaGeneral, conCostos });
              return (
                <div key={grupo.clave} className={indiceGrupo > 0 ? "print:break-before-page" : ""}>
                  <div className="no-imprimir mb-2 flex flex-wrap items-center gap-2">
                    <a href={enlaceWhatsAppProveedor(grupo.telefono, texto)} target="_blank" rel="noreferrer" className="btn btn-primario btn-sm">
                      Enviar por WhatsApp{grupo.telefono ? "" : " (elegir contacto)"}
                    </a>
                    <button type="button" onClick={() => copiar(grupo)} className="btn btn-fantasma btn-sm">
                      {copiado === grupo.clave ? "Copiado ✓" : "Copiar texto"}
                    </button>
                    {!grupo.telefono && <span className="text-xs text-slate-500">Este proveedor no tiene teléfono cargado.</span>}
                    {(grupo.flete_bulto > 0 || grupo.hora_corte) && (
                      <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-800" title="Dato interno: no sale en la nota ni en la tienda">
                        {grupo.hora_corte ? `Pedir antes de las ${grupo.hora_corte} h` : ""}
                        {grupo.hora_corte && grupo.flete_bulto > 0 ? " · " : ""}
                        {grupo.flete_bulto > 0 ? `Flete aprox. ${formatearPrecio(grupo.flete_bulto)} por bulto (sumalo al costo)` : ""}
                      </span>
                    )}
                  </div>
                  <article className="tarjeta p-6 text-[13px] text-slate-800 sm:p-8 print:border-0 print:p-0 print:shadow-none" aria-label={`Nota de pedido a ${grupo.proveedor}`}>
                    <header className="flex items-start justify-between gap-4 border-b-2 border-[#243f8c] pb-4">
                      <div className="flex items-center gap-3">
                        <img src="/rapel-isotipo.webp" alt="" className="h-14 w-auto" />
                        <div>
                          <p className="font-[family-name:var(--font-display)] text-2xl font-extrabold tracking-[0.14em] text-[#243f8c]">R.A.P.E.L</p>
                          <p className="text-xs text-slate-500">Repuestos, accesorios y herramientas</p>
                          <p className="text-xs text-slate-500">Tandil, Buenos Aires · WhatsApp {numeroLegible(configuracion.whatsapp_numero)}</p>
                        </div>
                      </div>
                      <div className="text-right">
                        <p className="text-lg font-bold uppercase tracking-wide text-slate-900">Nota de pedido a proveedor</p>
                        <p className="text-xs text-slate-500">N.º {numeroOrden || "borrador"}</p>
                        <p className="text-xs text-slate-500">Fecha: {hoy()}</p>
                      </div>
                    </header>

                    <section className="mt-4 grid gap-x-6 gap-y-1 sm:grid-cols-2 print:grid-cols-2">
                      <p><span className="text-slate-500">Proveedor:</span> {grupo.proveedor}</p>
                      <p><span className="text-slate-500">Teléfono:</span> {grupo.telefono || "—"}</p>
                      {grupo.contacto && <p><span className="text-slate-500">Contacto:</span> {grupo.contacto}</p>}
                      <p><span className="text-slate-500">Referencia:</span> pedido web {pedidoCorto}</p>
                    </section>

                    <table className="mt-5 w-full border-collapse text-[12.5px]">
                      <thead>
                        <tr className="border-y border-slate-300 bg-slate-50 text-left print:bg-transparent">
                          <th className="px-2 py-1.5">Cód. proveedor</th>
                          <th className="px-2 py-1.5">Cód. RAPEL</th>
                          <th className="px-2 py-1.5">Descripción</th>
                          <th className="px-2 py-1.5 text-right">Cant.</th>
                          {conCostos && <th className="px-2 py-1.5 text-right">Costo unit.</th>}
                          {conCostos && <th className="px-2 py-1.5 text-right">Subtotal</th>}
                        </tr>
                      </thead>
                      <tbody>
                        {grupo.items.map((item, i) => (
                          <tr key={`${item.codigo}-${i}`} className="border-b border-slate-200">
                            <td className="px-2 py-1.5 font-mono text-[11.5px]">{item.sku_proveedor || "—"}</td>
                            <td className="px-2 py-1.5 font-mono text-[11.5px]">{item.codigo}</td>
                            <td className="px-2 py-1.5">{item.nombre}{item.nota && <span className="block text-[11px] text-slate-500">{item.nota}</span>}</td>
                            <td className="px-2 py-1.5 text-right">{item.cantidad}</td>
                            {conCostos && <td className="whitespace-nowrap px-2 py-1.5 text-right">{item.costo_unitario === null ? "—" : formatearPrecio(item.costo_unitario)}</td>}
                            {conCostos && <td className="whitespace-nowrap px-2 py-1.5 text-right">{item.subtotal === null ? "—" : formatearPrecio(item.subtotal)}</td>}
                          </tr>
                        ))}
                      </tbody>
                    </table>

                    <section className="mt-4 ml-auto w-full max-w-xs space-y-1 text-[13px]">
                      <p className="flex justify-between text-slate-700"><span>Unidades</span><span>{grupo.items.reduce((s, i) => s + i.cantidad, 0)}</span></p>
                      {conCostos && (
                        <p className="flex justify-between border-t border-slate-300 pt-1.5 text-base font-bold text-slate-900"><span>Total estimado</span><span>{formatearPrecio(grupo.total)}</span></p>
                      )}
                      {conCostos && grupo.costos_incompletos && <p className="text-right text-[11px] text-slate-500">Hay renglones sin costo cargado.</p>}
                    </section>

                    {notaGeneral.trim() && (
                      <section className="mt-6 border-t border-slate-200 pt-3 text-xs text-slate-600">
                        <p className="whitespace-pre-line">{notaGeneral.trim()}</p>
                      </section>
                    )}
                    <p className="mt-10 grid grid-cols-2 gap-10 text-center text-xs text-slate-500 print:mt-16">
                      <span className="border-t border-slate-300 pt-1">Firma R.A.P.E.L</span>
                      <span className="border-t border-slate-300 pt-1">Recibido proveedor</span>
                    </p>
                  </article>
                </div>
              );
            })}
          </div>
        </>
      )}
    </main>
  );
}
