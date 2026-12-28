"use client";
/* eslint-disable @next/next/no-img-element */
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { esAdminLocal, mensajeError, pedidoAdmin } from "../../../lib/admin";
import { codigoVisible } from "../../../lib/catalogo.mjs";
import { BuscadorCliente, BuscadorProducto } from "../../../components/BuscadoresAdmin";
import { datosClienteFormulario, itemDesdeProducto } from "../../../lib/autocompletar.mjs";
import { useConfiguracionPublica } from "../../../lib/configuracion";
import { formatearPrecio } from "../../../lib/tienda.mjs";
import { desgloseIvaIncluido } from "../../../lib/etapa1.mjs";

const LEYENDA_NO_FISCAL = "Comprobante no válido como factura";

const CLAVE_NUMERO = "rapel_presupuesto_numero";

function hoy() {
  return new Date().toLocaleDateString("es-AR", { day: "2-digit", month: "2-digit", year: "numeric" });
}

function numeroLegible(digitos) {
  const m = String(digitos).match(/^54(9)?(\d{3})(\d{3})(\d{4})$/);
  return m ? `+54 ${m[1] ? "9 " : ""}${m[2]} ${m[3]}-${m[4]}` : `+${digitos}`;
}

function siguienteNumero() {
  if (typeof window === "undefined") return 1;
  return Number(window.localStorage.getItem(CLAVE_NUMERO) || 0) + 1;
}

export default function PresupuestosPage() {
  return (
    <Suspense fallback={<main className="mx-auto max-w-7xl px-4 py-6 text-sm text-slate-500">Cargando…</main>}>
      <Presupuestos />
    </Suspense>
  );
}

function Presupuestos() {
  const router = useRouter();
  const parametros = useSearchParams();
  const pedidoId = parametros.get("pedido") || "";
  // ?tipo=factura: mismo documento, como comprobante (sin CAE de ARCA todavía).
  const esFactura = Boolean(pedidoId) && parametros.get("tipo") === "factura";
  const configuracion = useConfiguracionPublica();

  const [tipo, setTipo] = useState(esFactura ? "Factura" : pedidoId ? "Nota de pedido" : "Presupuesto");
  const [fechaDocumento, setFechaDocumento] = useState("");
  const [numero, setNumero] = useState("");
  const [cliente, setCliente] = useState({ nombre: "", cuit: "", telefono: "", email: "", direccion: "" });
  const [items, setItems] = useState([]);
  const [descuento, setDescuento] = useState("0");
  const [validez, setValidez] = useState("7");
  const [observaciones, setObservaciones] = useState("");
  const [totalesPedido, setTotalesPedido] = useState(null);
  const [aviso, setAviso] = useState("");

  useEffect(() => {
    if (!esAdminLocal()) {
      router.replace("/login");
      return;
    }
    let activo = true;
    if (pedidoId) {
      pedidoAdmin(`/pedidos/${encodeURIComponent(pedidoId)}`).then((r) => {
        if (!activo) return;
        if (!r.ok) {
          setAviso(mensajeError(r, "No se pudo cargar el pedido."));
          return;
        }
        const p = r.datos;
        setNumero(String(p.numero || p._id || pedidoId).slice(-8).toUpperCase());
        setCliente({
          nombre: p.nombre_facturacion || "",
          cuit: p.dni_cuit || "",
          telefono: p.telefono || "",
          email: p.cliente_email || "",
          direccion: p.direccion_envio || p.direccion_facturacion || "",
        });
        setItems((p.items || []).map((i) => ({
          codigo: i.sku || i.codigo,
          nombre: i.nombre,
          cantidad: Number(i.cantidad) || 1,
          precio: Number(i.precio_unitario ?? i.precio ?? 0),
        })));
        setTotalesPedido({
          subtotal: Number(p.subtotal || 0),
          descuento: Number(p.descuento || 0),
          iva: Number(p.iva || 0),
          envio: Number(p.costo_envio || 0),
          total: Number(p.total || 0),
          ivaIncluido: Boolean(p.iva_incluido),
          entrega: p.tipo_entrega,
          estado: p.estado,
        });
        if (esFactura) {
          pedidoAdmin(`/facturas/comprobante/${encodeURIComponent(pedidoId)}`, { method: "POST" }).then((f) => {
            if (!activo) return;
            if (!f.ok) {
              setAviso(mensajeError(f, "No se pudo generar el comprobante. Revisá que el backend esté actualizado."));
              setNumero("");
              return;
            }
            setNumero(String(f.datos.numero || "").padStart(8, "0"));
            if (f.datos.fecha) {
              const fecha = new Date(f.datos.fecha);
              if (!Number.isNaN(fecha.getTime())) {
                setFechaDocumento(fecha.toLocaleDateString("es-AR", { day: "2-digit", month: "2-digit", year: "numeric" }));
              }
            }
          });
        }
      });
    } else {
      window.setTimeout(() => setNumero(String(siguienteNumero()).padStart(5, "0")), 0);
    }
    return () => {
      activo = false;
    };
  }, [pedidoId, esFactura, router]);

  const subtotal = items.reduce((suma, i) => suma + i.cantidad * i.precio, 0);
  const porcentajeDescuento = Math.min(100, Math.max(0, Number(String(descuento).replace(",", ".")) || 0));
  const montoDescuento = Math.round(subtotal * porcentajeDescuento) / 100;
  const total = subtotal - montoDescuento;

  function agregarProducto(producto) {
    setItems((lista) => {
      const existente = lista.find((i) => i.codigo && i.codigo === codigoVisible(producto));
      if (existente) return lista.map((i) => (i === existente ? { ...i, cantidad: i.cantidad + 1 } : i));
      const { codigo, nombre, cantidad, precio } = itemDesdeProducto(producto);
      return [...lista, { codigo, nombre, cantidad, precio }];
    });
  }

  // Elegir un producto en un renglón lo completa (código, descripción y precio) y conserva la cantidad.
  function completarRenglon(indice, producto) {
    const { codigo, nombre, precio } = itemDesdeProducto(producto);
    setItems((lista) => lista.map((item, i) => (i === indice ? { ...item, codigo, nombre, precio } : item)));
  }

  function cambiarItem(indice, campo, valor) {
    setItems((lista) => lista.map((item, i) => (i === indice ? { ...item, [campo]: valor } : item)));
  }

  function imprimir() {
    if (!pedidoId && typeof window !== "undefined") {
      const actual = Number(numero) || siguienteNumero();
      window.localStorage.setItem(CLAVE_NUMERO, String(Math.max(actual, Number(window.localStorage.getItem(CLAVE_NUMERO) || 0))));
    }
    window.print();
  }

  function nuevo() {
    setItems([]);
    setCliente({ nombre: "", cuit: "", telefono: "", email: "", direccion: "" });
    setObservaciones("");
    setDescuento("0");
    setTotalesPedido(null);
    setTipo("Presupuesto");
    setFechaDocumento("");
    setNumero(String(siguienteNumero()).padStart(5, "0"));
    if (pedidoId) router.replace("/admin/presupuestos");
  }

  const usaTotalesPedido = Boolean(totalesPedido);

  return (
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 print:max-w-none print:p-0">
      <div className="no-imprimir flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Presupuestos y notas de pedido</h1>
          <p className="mt-1 text-sm text-slate-500">
            Armá el documento, revisalo a la derecha y tocá &quot;Imprimir o guardar PDF&quot; (en la ventana de impresión elegí &quot;Guardar como PDF&quot;).
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={nuevo} className="btn btn-fantasma btn-sm">Nuevo en blanco</button>
          <button type="button" onClick={imprimir} disabled={items.length === 0} className="btn btn-primario">Imprimir o guardar PDF</button>
        </div>
      </div>
      {aviso && <p role="alert" className="no-imprimir mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{aviso}</p>}

      <div className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)] print:block">
        {/* EDITOR */}
        <section className="no-imprimir space-y-4" aria-label="Datos del documento">
          <div className="tarjeta space-y-3 p-4">
            <div className="grid grid-cols-2 gap-3">
              <label className="grid gap-1 text-xs font-medium text-slate-600">
                Tipo de documento
                <select value={tipo} onChange={(e) => setTipo(e.target.value)} className="campo text-sm" disabled={esFactura}>
                  {esFactura && <option>Factura</option>}
                  <option>Presupuesto</option>
                  <option>Nota de pedido</option>
                </select>
              </label>
              <label className="grid gap-1 text-xs font-medium text-slate-600">
                Número
                <input value={numero} onChange={(e) => setNumero(e.target.value)} readOnly={esFactura} className="campo text-sm" />
              </label>
            </div>
            {[
              ["nombre", "Cliente (nombre o razón social)"],
              ["cuit", "DNI / CUIT"],
              ["telefono", "Teléfono"],
              ["email", "Email"],
              ["direccion", "Dirección"],
            ].map(([clave, etiqueta]) => (
              <label key={clave} className="grid gap-1 text-xs font-medium text-slate-600">
                {etiqueta}
                {clave === "nombre" ? (
                  <BuscadorCliente
                    valor={cliente.nombre}
                    alCambiar={(v) => setCliente((c) => ({ ...c, nombre: v }))}
                    alElegir={(elegido) => setCliente(datosClienteFormulario(elegido))}
                    textoAlElegir={(elegido) => datosClienteFormulario(elegido).nombre}
                    placeholder="Escribí nombre, email o CUIT de un cliente registrado"
                    className="campo w-full text-sm"
                  />
                ) : (
                  <input value={cliente[clave]} onChange={(e) => setCliente((c) => ({ ...c, [clave]: e.target.value }))} className="campo text-sm" />
                )}
              </label>
            ))}
          </div>

          <div className="tarjeta p-4">
            <label htmlFor="presupuesto-producto" className="grid gap-1 text-xs font-medium text-slate-600">
              Agregar producto del catálogo
            </label>
            <BuscadorProducto id="presupuesto-producto" alElegir={agregarProducto} className="campo mt-1 w-full text-sm" />
            <p className="mt-1 text-[11px] text-slate-400">↑ ↓ para elegir, Enter para agregar. Si el producto ya está, suma una unidad.</p>
            <button
              type="button"
              onClick={() => setItems((l) => [...l, { codigo: "", nombre: "", cantidad: 1, precio: 0 }])}
              className="btn btn-fantasma btn-sm mt-2"
            >
              + Renglón libre
            </button>

            {items.length > 0 && (
              <ul className="mt-3 space-y-2">
                {items.map((item, i) => (
                  <li key={i} className="rounded-lg border border-slate-200 p-2">
                    <BuscadorProducto
                      valor={item.nombre}
                      alCambiar={(v) => cambiarItem(i, "nombre", v)}
                      alElegir={(p) => completarRenglon(i, p)}
                      limpiarAlElegir={false}
                      textoAlElegir={(p) => p.nombre || ""}
                      className="campo min-h-0 w-full py-1 text-sm"
                      aria-label="Descripción"
                      placeholder="Descripción (o buscá en el catálogo)"
                    />
                    <div className="mt-1.5 grid grid-cols-[1fr_70px_1fr_auto] items-center gap-1.5">
                      <BuscadorProducto
                        valor={item.codigo}
                        alCambiar={(v) => cambiarItem(i, "codigo", v)}
                        alElegir={(p) => completarRenglon(i, p)}
                        limpiarAlElegir={false}
                        textoAlElegir={(p) => codigoVisible(p)}
                        className="campo min-h-0 w-full py-1 font-mono text-xs"
                        claseLista="min-w-[18rem] sm:min-w-[22rem]"
                        aria-label="Código"
                        placeholder="Código"
                      />
                      <input type="number" min="1" step="1" value={item.cantidad} onChange={(e) => cambiarItem(i, "cantidad", Math.max(1, Number(e.target.value) || 1))} className="campo min-h-0 py-1 text-sm" aria-label="Cantidad" />
                      <input type="number" min="0" step="0.01" value={item.precio} onChange={(e) => cambiarItem(i, "precio", Math.max(0, Number(e.target.value) || 0))} className="campo min-h-0 py-1 text-sm" aria-label="Precio unitario" />
                      <button type="button" onClick={() => setItems((l) => l.filter((_, j) => j !== i))} className="btn btn-peligro btn-sm px-2" aria-label="Quitar renglón">✕</button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="tarjeta grid grid-cols-2 gap-3 p-4">
            {!usaTotalesPedido && (
              <>
                <label className="grid gap-1 text-xs font-medium text-slate-600">
                  Descuento %
                  <input value={descuento} onChange={(e) => setDescuento(e.target.value)} inputMode="decimal" className="campo text-sm" />
                </label>
                <label className="grid gap-1 text-xs font-medium text-slate-600">
                  Validez (días)
                  <input value={validez} onChange={(e) => setValidez(e.target.value)} inputMode="numeric" className="campo text-sm" />
                </label>
              </>
            )}
            <label className="col-span-2 grid gap-1 text-xs font-medium text-slate-600">
              Observaciones
              <textarea rows={3} value={observaciones} onChange={(e) => setObservaciones(e.target.value)} className="campo text-sm" placeholder="Forma de pago, plazo de entrega, etc." />
            </label>
          </div>
        </section>

        {/* DOCUMENTO IMPRIMIBLE */}
        <article className="tarjeta p-6 text-[13px] text-slate-800 sm:p-8 print:border-0 print:p-0 print:shadow-none" aria-label="Vista previa del documento">
          <header className="flex items-start justify-between gap-4 border-b-2 border-[#28499a] pb-4">
            <div className="flex items-center gap-3">
              <img src="/rapel-isotipo.webp" alt="" className="h-14 w-auto" />
              <div>
                <p className="font-[family-name:var(--font-display)] text-2xl font-extrabold tracking-[0.14em] text-[#28499a]">R.A.P.E.L</p>
                <p className="text-xs text-slate-500">Repuestos, accesorios y herramientas</p>
                <p className="text-xs text-slate-500">Tandil, Buenos Aires · WhatsApp {numeroLegible(configuracion.whatsapp_numero)}</p>
              </div>
            </div>
            <div className="text-right">
              <p className="text-lg font-bold uppercase tracking-wide text-slate-900">{tipo}</p>
              <p className="text-xs text-slate-500">N.º {numero || "—"}</p>
              <p className="text-xs text-slate-500">Fecha: {fechaDocumento || hoy()}</p>
              {tipo === "Factura" && (
                <p className="mt-1 rounded border border-red-300 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-red-700">{LEYENDA_NO_FISCAL}</p>
              )}
            </div>
          </header>

          <section className="mt-4 grid gap-x-6 gap-y-1 sm:grid-cols-2 print:grid-cols-2">
            <p><span className="text-slate-500">Cliente:</span> {cliente.nombre || "—"}</p>
            <p><span className="text-slate-500">DNI / CUIT:</span> {cliente.cuit || "—"}</p>
            <p><span className="text-slate-500">Teléfono:</span> {cliente.telefono || "—"}</p>
            <p><span className="text-slate-500">Email:</span> {cliente.email || "—"}</p>
            <p className="sm:col-span-2 print:col-span-2"><span className="text-slate-500">Dirección:</span> {cliente.direccion || "—"}</p>
          </section>

          <table className="mt-5 w-full border-collapse text-[12.5px]">
            <thead>
              <tr className="border-y border-slate-300 bg-slate-50 text-left print:bg-transparent">
                <th className="px-2 py-1.5">Código</th>
                <th className="px-2 py-1.5">Descripción</th>
                <th className="px-2 py-1.5 text-right">Cant.</th>
                <th className="px-2 py-1.5 text-right">P. unit.</th>
                <th className="px-2 py-1.5 text-right">Subtotal</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr><td colSpan={5} className="px-2 py-6 text-center text-slate-400">Agregá productos desde el panel de la izquierda.</td></tr>
              ) : items.map((item, i) => (
                <tr key={i} className="border-b border-slate-200">
                  <td className="px-2 py-1.5 font-mono text-[11.5px]">{item.codigo}</td>
                  <td className="px-2 py-1.5">{item.nombre}</td>
                  <td className="px-2 py-1.5 text-right">{item.cantidad}</td>
                  <td className="whitespace-nowrap px-2 py-1.5 text-right">{formatearPrecio(item.precio)}</td>
                  <td className="whitespace-nowrap px-2 py-1.5 text-right">{formatearPrecio(item.cantidad * item.precio)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <section className="mt-4 ml-auto w-full max-w-xs space-y-1 text-[13px]">
            {usaTotalesPedido ? (
              <>
                <Fila etiqueta="Subtotal" valor={totalesPedido.subtotal} />
                {totalesPedido.descuento > 0 && <Fila etiqueta="Descuento" valor={-totalesPedido.descuento} />}
                {!totalesPedido.ivaIncluido && totalesPedido.iva > 0 && <Fila etiqueta="IVA" valor={totalesPedido.iva} />}
                {totalesPedido.envio > 0 && <Fila etiqueta="Envío" valor={totalesPedido.envio} />}
                <Fila etiqueta="Total" valor={totalesPedido.total} fuerte />
                {totalesPedido.ivaIncluido && totalesPedido.iva > 0 && (
                  <p className="pt-1 text-right text-[11px] text-slate-500">
                    IVA incluido (21%): {formatearPrecio(totalesPedido.iva)} · Neto gravado: {formatearPrecio(Math.max(0, totalesPedido.subtotal - totalesPedido.descuento - totalesPedido.iva))}
                  </p>
                )}
              </>
            ) : (
              <>
                <Fila etiqueta="Subtotal" valor={subtotal} />
                {montoDescuento > 0 && <Fila etiqueta={`Descuento ${porcentajeDescuento} %`} valor={-montoDescuento} />}
                <Fila etiqueta="Total" valor={total} fuerte />
                <p className="pt-1 text-right text-[11px] text-slate-500">Precios en pesos, IVA incluido ({formatearPrecio(desgloseIvaIncluido(total).iva)}).</p>
              </>
            )}
          </section>

          {(observaciones || !usaTotalesPedido) && (
            <section className="mt-6 border-t border-slate-200 pt-3 text-xs text-slate-600">
              {!usaTotalesPedido && tipo === "Presupuesto" && <p>Presupuesto válido por {validez || "7"} días. Precios sujetos a disponibilidad de stock.</p>}
              {observaciones && <p className="mt-1 whitespace-pre-line">{observaciones}</p>}
            </section>
          )}
          {usaTotalesPedido && (
            <p className="mt-6 text-xs text-slate-500">
              Pedido web {pedidoId} · Entrega: {totalesPedido.entrega === "ENVIO" ? "envío a domicilio" : "retiro"} · Estado: {String(totalesPedido.estado || "").toLowerCase()}
            </p>
          )}
          {tipo === "Factura" && (
            <p className="mt-4 text-center text-[11px] font-semibold uppercase tracking-wide text-red-700">
              {LEYENDA_NO_FISCAL} · Documento interno sin CAE (pendiente integración con ARCA)
            </p>
          )}
          <p className="mt-10 grid grid-cols-2 gap-10 text-center text-xs text-slate-500 print:mt-16">
            <span className="border-t border-slate-300 pt-1">Firma R.A.P.E.L</span>
            <span className="border-t border-slate-300 pt-1">Firma del cliente</span>
          </p>
        </article>
      </div>
    </main>
  );
}

function Fila({ etiqueta, valor, fuerte = false }) {
  return (
    <p className={`flex justify-between ${fuerte ? "border-t border-slate-300 pt-1.5 text-base font-bold text-slate-900" : "text-slate-700"}`}>
      <span>{etiqueta}</span>
      <span>{valor < 0 ? `− ${formatearPrecio(-valor)}` : formatearPrecio(valor)}</span>
    </p>
  );
}
