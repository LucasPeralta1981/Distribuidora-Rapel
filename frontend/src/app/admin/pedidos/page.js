"use client";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { rutaFacturaPedido } from "../../../lib/etapa1.mjs";
import { motivoValido } from "../../../lib/etapa4.mjs";
import CampoPassword from "../../../components/CampoPassword";
import { BuscadorProducto, BuscadorProveedor } from "../../../components/BuscadoresAdmin";
import {
  colorEstadoPedido,
  combinarParaPreparar,
  cuerpoDevolucion,
  esPagadoParaPreparar,
  esPagoDevuelto,
  esParaPreparar,
  ordenarParaPreparar,
  puedeDevolver,
  textoEstadoPedido,
} from "../../../lib/pedidosAdmin.mjs";
import { leerMarcasLocales, rutaPedirAProveedor, tienePedidoAProveedor } from "../../../lib/pedidoProveedor.mjs";
import { AvisoArca, BotonFacturaArca, leerEstadoArca } from "../../../components/FacturaArca";
import { idCorto, rutaFichaPedido } from "../../../lib/bandejaHoy.mjs";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function AdminPedidosPage() {
  const [pedidos, setPedidos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filtro, setFiltro] = useState("pendientes"); // Estado inicial: pendientes
  const [mensaje, setMensaje] = useState(null);
  const [pedidoEnProceso, setPedidoEnProceso] = useState("");
  const [seccion, setSeccion] = useState("pedidos");
  const [marcasProveedor, setMarcasProveedor] = useState({});
  const [estadoArca, setEstadoArca] = useState(null);
  const router = useRouter();

  // Enlaces viejos del mail de aviso (/admin/pedidos?pedido=ID): abren la ficha.
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("pedido");
    if (id) router.replace(rutaFichaPedido(id));
  }, [router]);

  // Factura electrónica ARCA: sin certificado configurado queda apagada.
  useEffect(() => {
    let vigente = true;
    leerEstadoArca().then((estado) => { if (vigente) setEstadoArca(estado); });
    return () => { vigente = false; };
  }, []);

  const alEmitirFactura = (resultado) => {
    const factura = resultado?.factura || {};
    const texto = resultado?.ya_emitida
      ? `El pedido ya tenía la Factura ${factura.letra} ${factura.numero_fiscal}.`
      : `Factura ${factura.letra} ${factura.numero_fiscal} emitida · CAE ${factura.cae}${resultado?.recuperada ? " (recuperada de ARCA)" : ""}.`;
    setMensaje({ tipo: "exito", texto });
    cargarPedidos(filtro);
  };

  // Pedidos a los que ya se les armó la nota al proveedor sin el backend nuevo.
  useEffect(() => {
    const id = window.setTimeout(() => setMarcasProveedor(leerMarcasLocales(window.localStorage)), 0);
    return () => window.clearTimeout(id);
  }, []);

  const cargarPedidos = useCallback(async (estado, signal) => {
    const token = localStorage.getItem("token");
    let endpoint = "";

    switch(estado) {
      case "pendientes": endpoint = "/admin/pedidos/pendientes"; break;
      case "preparando": endpoint = "/admin/pedidos/preparando"; break;
      case "despachados": endpoint = "/admin/pedidos/despachados"; break;
      case "entregados": endpoint = "/admin/pedidos/entregados"; break;
      case "cancelados": endpoint = "/admin/pedidos/cancelados"; break;
      default: endpoint = "/admin/pedidos";
    }

    const pedir = async (ruta) => {
      const res = await fetch(`${API_URL}${ruta}`, {
        headers: {
          "Authorization": `Bearer ${token}`,
          "Content-Type": "application/json"
        },
        signal,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const error = new Error(data.detail || "No se pudieron cargar los pedidos.");
        error.status = res.status;
        throw error;
      }
      if (!Array.isArray(data)) throw new Error("El servidor devolvió los pedidos en un formato inesperado.");
      return data;
    };

    try {
      if (estado === "pendientes") {
        // Pendientes + pagados (Mercado Pago, transferencia aprobada), pagados primero.
        let lista;
        try {
          lista = await pedir("/admin/pedidos/para-preparar");
        } catch (err) {
          if (err.status !== 404) throw err;
          // Servidor anterior: suma los pagados desde el listado completo.
          const [pendientes, todos] = await Promise.all([pedir(endpoint), pedir("/admin/pedidos").catch(() => [])]);
          lista = combinarParaPreparar(pendientes, todos);
        }
        setPedidos(ordenarParaPreparar(lista.filter(esParaPreparar)));
      } else {
        setPedidos(await pedir(endpoint));
      }
    } catch (err) {
      if (err.name === "AbortError") return;
      console.error("Error de conexión:", err);
      setMensaje({ tipo: "error", texto: err.message || "No se pudieron cargar los pedidos." });
      setPedidos([]);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (seccion !== "pedidos") return undefined;
    const tipo = localStorage.getItem("userRole") || localStorage.getItem("userTipo");
    if (!tipo || tipo.toUpperCase() !== "ADMIN") {
      router.replace("/login");
      return undefined;
    }

    const controller = new AbortController();
    const request = window.setTimeout(() => cargarPedidos(filtro, controller.signal), 0);
    return () => {
      window.clearTimeout(request);
      controller.abort();
    };
  }, [cargarPedidos, filtro, router, seccion]);

  // Función para cambiar el estado del pedido
  const cambiarEstado = async (pedidoId, nuevoEstado) => {
    if (nuevoEstado === "cancelar" && !window.confirm("¿Cancelar este pedido? Se devuelve el stock y no se puede deshacer.")) return;
    const endpointMap = {
      "preparar": `/admin/pedido/${pedidoId}/preparar`,
      "despachar": `/admin/pedido/${pedidoId}/despachar`,
      "entregar": `/admin/pedido/${pedidoId}/entregar`,
      "cancelar": `/admin/pedido/${pedidoId}/cancelar`
    };

    const endpoint = endpointMap[nuevoEstado];
    if (!endpoint) return;

    setPedidoEnProceso(pedidoId);
    setMensaje(null);
    const token = localStorage.getItem("token");

    try {
      const res = await fetch(`${API_URL}${endpoint}`, {
        method: "PUT",
        headers: {
          "Authorization": `Bearer ${token}`,
          "Content-Type": "application/json"
        }
      });

      if (res.ok) {
        await cargarPedidos(filtro);
        const resultado = { preparar: "preparación", despachar: "despacho", entregar: "entrega", cancelar: "cancelación" }[nuevoEstado];
        setMensaje({ tipo: "exito", texto: `El pedido ${pedidoId} pasó a ${resultado}.` });
      } else {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || "Error al actualizar el pedido");
      }
    } catch (err) {
      setMensaje({ tipo: "error", texto: err.message || "No se pudo actualizar el pedido." });
    } finally {
      setPedidoEnProceso("");
    }
  };

  const [medioPago, setMedioPago] = useState({});

  const registrarPago = async (pedidoId) => {
    // Etapa 4: marcar un pago exige motivo/referencia (queda en Auditoría).
    const nota = window.prompt("Motivo o referencia del pago (obligatorio, queda en Auditoría):");
    if (nota === null) return;
    if (!motivoValido(nota)) {
      setMensaje({ tipo: "error", texto: "Indicá un motivo o referencia de al menos 5 caracteres." });
      return;
    }
    setPedidoEnProceso(pedidoId);
    setMensaje(null);
    try {
      const datos = await solicitudAdmin(`/admin/pedido/${pedidoId}/registrar-pago`, {
        method: "PUT",
        body: JSON.stringify({ medio: medioPago[pedidoId] || "EFECTIVO", nota: nota.trim() }),
      });
      await cargarPedidos(filtro);
      setMensaje({
        tipo: "exito",
        texto: datos.numero_factura
          ? `Pago registrado. Factura N° ${datos.numero_factura} generada.`
          : "Pago registrado.",
      });
    } catch (err) {
      setMensaje({ tipo: "error", texto: err.message || "No se pudo registrar el pago." });
    } finally {
      setPedidoEnProceso("");
    }
  };


  // Devolución de un pedido ya cobrado: el admin ya devolvió el dinero por
  // fuera (Mercado Pago, banco o efectivo); acá queda registrado, el pedido
  // pasa a CANCELADO con pago DEVUELTO y, si se elige, el stock vuelve.
  const devolverPedido = async (pedido) => {
    const pedidoId = pedido._id;
    const motivo = window.prompt(`Devolución del pedido #${pedidoId}.\nMotivo (obligatorio, queda en Auditoría):`);
    if (motivo === null) return;
    const armado = cuerpoDevolucion(motivo, true);
    if (armado.error) {
      setMensaje({ tipo: "error", texto: armado.error });
      return;
    }
    const reponerStock = window.confirm(
      "¿Vuelven los productos al stock?\n\nAceptar: sí, se reponen (mercadería devuelta o no entregada).\nCancelar: no se reponen (por ejemplo, producto dañado)."
    );
    const total = Number(pedido.total || 0).toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const confirmado = window.confirm(
      `¿Confirmás la devolución del pedido #${pedidoId} por $${total}?\n\n` +
      `• El pedido queda CANCELADO y el pago como DEVUELTO.\n` +
      `• Stock: ${reponerStock ? "se repone" : "NO se repone"}.\n` +
      `• Esto no devuelve el dinero: hacelo vos desde Mercado Pago, el banco o en efectivo.\n\nNo se puede deshacer.`
    );
    if (!confirmado) return;
    setPedidoEnProceso(pedidoId);
    setMensaje(null);
    try {
      const datos = await solicitudAdmin(`/admin/pedido/${pedidoId}/devolver`, {
        method: "PUT",
        body: JSON.stringify(cuerpoDevolucion(motivo, reponerStock).cuerpo),
      });
      await cargarPedidos(filtro);
      const avisos = Array.isArray(datos.avisos) ? datos.avisos : [];
      setMensaje({
        tipo: "exito",
        texto: [datos.ya_devuelto ? "El pedido ya figuraba como devuelto." : "Devolución registrada.", ...avisos].join(" "),
      });
    } catch (err) {
      setMensaje({ tipo: "error", texto: err.message || "No se pudo registrar la devolución." });
    } finally {
      setPedidoEnProceso("");
    }
  };

  // Formatear estado y color para mostrar en la tabla
  const obtenerEstadoTexto = textoEstadoPedido;
  const obtenerColorEstado = colorEstadoPedido;

  return (
    <div className="min-h-screen bg-[#f5f7fa] p-4 sm:p-6">
      <div className="max-w-7xl mx-auto">
        {/* Encabezado */}
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <h1 className="text-2xl font-bold text-gray-900 sm:text-3xl">Gestión de pedidos</h1>
        </div>

        <nav aria-label="Administración" className="mb-6 flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-white p-2 shadow-sm">
          {[
            ["pedidos", "Pedidos"],
            ["clientes", "Clientes"],
            ["proveedores", "Proveedores"],
            ["compras", "Compras a proveedor"],
            ["envios", "Envíos"],
          ].map(([id, etiqueta]) => (
            <button key={id} type="button" aria-pressed={seccion === id} onClick={() => setSeccion(id)} className={`min-h-10 rounded-lg px-4 py-2 text-sm font-semibold transition ${seccion === id ? "bg-[#173274] text-white" : "text-slate-700 hover:bg-slate-100"}`}>
              {etiqueta}
            </button>
          ))}
        </nav>

        {mensaje && (
          <div
            role={mensaje.tipo === "error" ? "alert" : "status"}
            className={`mb-5 rounded-lg p-4 ${mensaje.tipo === "error" ? "bg-red-100 text-red-800" : "bg-green-100 text-green-800"}`}
          >
            {mensaje.texto}
          </div>
        )}

        {seccion === "clientes" && <PanelClientes />}
        {seccion === "proveedores" && <PanelProveedores />}
        {seccion === "compras" && <PanelCompras />}
        {seccion === "envios" && <PanelEnvios />}

        {seccion === "pedidos" && <>
        <AvisoArca estado={estadoArca} />
        {/* Filtros de Estado */}
        <div className="bg-white p-4 rounded-lg shadow mb-6">
          <h2 className="text-lg font-semibold text-gray-700 mb-3">Filtrar por estado</h2>
          <div className="flex gap-2 flex-wrap">
            {[
              { id: "pendientes", label: "Pendientes y pagados" },
              { id: "preparando", label: "Preparando" },
              { id: "despachados", label: "Despachados" },
              { id: "entregados", label: "Entregados" },
              { id: "cancelados", label: "Cancelados" }
            ].map((estado) => (
              <button
                key={estado.id}
                type="button"
                aria-pressed={filtro === estado.id}
                onClick={() => {
                  if (filtro === estado.id) return;
                  setLoading(true);
                  setMensaje(null);
                  setFiltro(estado.id);
                }}
                className={`px-4 py-2 rounded-lg font-medium transition ${
                  filtro === estado.id 
                    ? "bg-[#243f8c] text-white shadow-sm" 
                    : "bg-gray-200 text-gray-700 hover:bg-gray-300"
                }`}
              >
                {estado.label}
              </button>
            ))}
          </div>
        </div>

        {/* Lista de Pedidos */}
        {loading ? (
          <div className="bg-white p-8 rounded-lg shadow text-center">
            <p className="text-gray-500 text-lg">Cargando pedidos…</p>
          </div>
        ) : pedidos.length === 0 ? (
          <div className="bg-white p-8 rounded-lg shadow text-center">
            <p className="text-gray-500 text-lg">No hay pedidos en esta categoría.</p>
          </div>
        ) : (
          <div className="bg-white rounded-lg shadow overflow-hidden">
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead className="bg-gray-50 border-b">
                  <tr>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      # Pedido
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      Cliente
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      Total
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      Estado actual
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      Acciones
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200">
                  {pedidos.map((pedido) => (
                    <tr key={pedido._id} className={`transition ${esPagadoParaPreparar(pedido) ? "bg-emerald-50 hover:bg-emerald-100 border-l-4 border-l-emerald-500" : "hover:bg-gray-50"}`}>
                      <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                        <a href={rutaFichaPedido(pedido._id)} className="font-mono text-[#243f8c] hover:underline" title={pedido._id}>#{idCorto(pedido._id)}</a>
                        {pedido.fecha && <span className="block text-xs font-normal text-gray-500">{new Date(pedido.fecha).toLocaleDateString("es-AR")}</span>}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600">
                        <div className="font-medium">{pedido.cliente_email || "Sin email"}</div>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900 font-bold">
                        ${Number(pedido.total || 0).toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full border ${obtenerColorEstado(pedido.estado)}`}>
                          {obtenerEstadoTexto(pedido.estado)}
                        </span>
                        {esPagoDevuelto(pedido) && (
                          <span className="ml-1 inline-flex rounded-full border border-red-300 bg-red-50 px-2 text-xs font-semibold leading-5 text-red-700">
                            Pago devuelto
                          </span>
                        )}
                        {tienePedidoAProveedor(pedido, marcasProveedor) && (
                          <a href={rutaPedirAProveedor(pedido._id)} title={(pedido.ordenes_compra || []).map((o) => `${o.numero} · ${o.proveedor}`).join(" | ") || "Nota al proveedor generada"} className="ml-1 inline-flex rounded-full border border-indigo-300 bg-indigo-50 px-2 text-xs font-semibold leading-5 text-indigo-800">
                            Pedido a proveedor ✓
                          </a>
                        )}
                        {pedido.revision?.estado === "PENDIENTE" && (
                          <a href="/admin/pagos" title={(pedido.revision.motivos || []).join(" · ")} className="ml-1 inline-flex rounded-full border border-red-300 bg-red-50 px-2 text-xs font-semibold leading-5 text-red-700">
                            Revisar
                          </a>
                        )}
                      </td>
                      <td className="px-6 py-4 text-sm">
                       <div className="flex min-w-[280px] max-w-[560px] flex-wrap items-center gap-2">
                        {/* Botones dinámicos según el estado actual */}
                        {pedido.estado !== "CANCELADO" && pedido.estado_pago !== "APROBADO" && (
                          <span className="inline-flex items-center gap-1">
                            <select
                              aria-label="Medio de pago"
                              value={medioPago[pedido._id] || "EFECTIVO"}
                              onChange={(e) => setMedioPago({ ...medioPago, [pedido._id]: e.target.value })}
                              className="rounded border border-emerald-600 px-1 py-1 text-xs"
                            >
                              <option value="EFECTIVO">Efectivo</option>
                              <option value="TRANSFERENCIA">Transferencia</option>
                              <option value="MERCADOPAGO">Mercado Pago</option>
                              <option value="TARJETA">Tarjeta</option>
                              <option value="OTRO">Otro</option>
                            </select>
                            <button
                              type="button"
                              onClick={() => registrarPago(pedido._id)}
                              disabled={pedidoEnProceso === pedido._id}
                              className="text-emerald-700 hover:text-emerald-900 font-medium border border-emerald-600 px-2 py-1 rounded hover:bg-emerald-50 transition"
                            >
                              Registrar pago y facturar
                            </button>
                          </span>
                        )}
                        {esParaPreparar(pedido) && (
                          <button 
                            type="button"
                            onClick={() => cambiarEstado(pedido._id, "preparar")}
                            disabled={pedidoEnProceso === pedido._id}
                            className="text-blue-600 hover:text-blue-900 font-medium border border-blue-600 px-2 py-1 rounded hover:bg-blue-50 transition"
                          >
                            Preparar
                          </button>
                        )}
                        {pedido.estado === "PREPARANDO" && (
                          <button 
                            type="button"
                            onClick={() => cambiarEstado(pedido._id, "despachar")}
                            disabled={pedidoEnProceso === pedido._id}
                            className="text-purple-600 hover:text-purple-900 font-medium border border-purple-600 px-2 py-1 rounded hover:bg-purple-50 transition"
                          >
                            Despachar
                          </button>
                        )}
                        {pedido.estado === "DESPACHADO" && (
                          <button 
                            type="button"
                            onClick={() => cambiarEstado(pedido._id, "entregar")}
                            disabled={pedidoEnProceso === pedido._id}
                            className="text-green-600 hover:text-green-900 font-medium border border-green-600 px-2 py-1 rounded hover:bg-green-50 transition"
                          >
                            Entregar
                          </button>
                        )}
                        {pedido.estado !== "CANCELADO" && (
                          <a
                            href={rutaPedirAProveedor(pedido._id)}
                            title="Armar la orden de compra al proveedor con lo que falta de este pedido"
                            className={`inline-block font-medium border px-2 py-1 rounded transition ${esParaPreparar(pedido) && !tienePedidoAProveedor(pedido, marcasProveedor) ? "text-amber-800 border-amber-500 hover:bg-amber-50" : "text-slate-700 border-slate-400 hover:bg-slate-50"}`}
                          >
                            Pedir a proveedor
                          </a>
                        )}
                        <a
                          href={`/admin/presupuestos?pedido=${encodeURIComponent(pedido._id)}`}
                          className="inline-block text-[#243f8c] hover:text-[#1f3a7d] font-medium border border-[#243f8c] px-2 py-1 rounded hover:bg-blue-50 transition"
                        >
                          Nota de pedido
                        </a>
                        {/* Un solo botón "Factura": abre el comprobante (formato presupuesto, numerado) listo para imprimir o guardar en PDF. */}
                        {pedido.estado !== "CANCELADO" && (
                          <a
                            href={rutaFacturaPedido(pedido._id)}
                            title="Comprobante interno del pedido (formato presupuesto, no válido como factura fiscal; la factura con CAE es el botón Factura ARCA). Desde ahí se imprime o se guarda en PDF."
                            className="inline-block text-[#243f8c] hover:text-[#1f3a7d] font-medium border border-[#243f8c] px-2 py-1 rounded hover:bg-blue-50 transition"
                          >
                            Factura
                          </a>
                        )}
                        <BotonFacturaArca
                          pedido={pedido}
                          estado={estadoArca}
                          alEmitir={alEmitirFactura}
                          alError={(texto) => setMensaje({ tipo: "error", texto })}
                        />
                        <a
                          href={rutaFichaPedido(pedido._id)}
                          title="Ficha del pedido: cliente, productos, pagos, entrega, historial, factura y notas internas"
                          className="inline-block text-slate-700 font-medium border border-slate-400 px-2 py-1 rounded hover:bg-slate-50 transition"
                        >
                          Ver detalle
                        </a>
                        {pedido.estado !== "CANCELADO" && (
                          <a
                            href={`/admin/seriales?pedido=${encodeURIComponent(pedido._id)}`}
                            className="inline-block text-slate-700 font-medium border border-slate-400 px-2 py-1 rounded hover:bg-slate-50 transition"
                          >
                            Seriales
                          </a>
                        )}
                        {puedeDevolver(pedido) && (
                          <button
                            type="button"
                            onClick={() => devolverPedido(pedido)}
                            disabled={pedidoEnProceso === pedido._id}
                            title="Registrar la devolución de un pedido ya pagado (pide motivo y si se repone el stock)"
                            className="text-red-700 hover:text-red-900 font-medium border border-red-700 px-2 py-1 rounded hover:bg-red-50 transition"
                          >
                            Devolver
                          </button>
                        )}
                        {pedido.estado !== "CANCELADO" && pedido.estado_pago !== "APROBADO" && (
                          <button 
                            type="button"
                            onClick={() => cambiarEstado(pedido._id, "cancelar")}
                            disabled={pedidoEnProceso === pedido._id}
                            className="text-red-600 hover:text-red-900 font-medium border border-red-600 px-2 py-1 rounded hover:bg-red-50 transition"
                          >
                            Cancelar
                          </button>
                        )}
                       </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
        </>}
      </div>
    </div>
  );
}

async function solicitudAdmin(path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("Authorization", `Bearer ${localStorage.getItem("token") || ""}`);
  if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const respuesta = await fetch(`${API_URL}${path}`, { ...options, headers });
  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    const detalle = Array.isArray(datos.detail) ? datos.detail.map((item) => item.msg).filter(Boolean).join(" ") : datos.detail;
    throw new Error(detalle || "No se pudo completar la operación.");
  }
  return datos;
}

function PanelClientes() {
  const formularioInicial = { tipo: "B2C", nombre: "", email: "", telefono: "", password: "", empresa: "", cuit: "", direccion: "", localidad: "", provincia: "" };
  const [clientes, setClientes] = useState([]);
  const [formulario, setFormulario] = useState(formularioInicial);
  const [mensaje, setMensaje] = useState("");
  const [cargando, setCargando] = useState(false);
  const esB2B = formulario.tipo === "B2B";

  const cargar = async () => {
    try { setClientes(await solicitudAdmin("/clientes/")); }
    catch (error) { setMensaje(error.message); }
  };
  useEffect(() => {
    let vigente = true;
    solicitudAdmin("/clientes/").then((datos) => { if (vigente) setClientes(datos); }).catch((error) => { if (vigente) setMensaje(error.message); });
    return () => { vigente = false; };
  }, []);

  const crear = async (evento) => {
    evento.preventDefault(); setCargando(true); setMensaje("");
    try {
      const resultado = await solicitudAdmin("/clientes/", { method: "POST", body: JSON.stringify(formulario) });
      setMensaje(`Cuenta ${resultado.tipo || formulario.tipo} creada. La persona deberá cambiar la contraseña temporal al ingresar.`);
      setFormulario(formularioInicial);
      await cargar();
    } catch (error) { setMensaje(error.message); }
    finally { setCargando(false); }
  };

  const campo = (key, label, type = "text", required = false, extra = {}) => type === "password" ? (
    <div key={key}><label htmlFor={`cliente-${key}`} className="block text-sm font-medium text-slate-700">{label}{required && " *"}</label><CampoPassword id={`cliente-${key}`} required={required} value={formulario[key]} onChange={(e) => setFormulario((actual) => ({ ...actual, [key]: e.target.value }))} contenedorClassName="mt-1" className="w-full rounded-lg border border-slate-300 px-3 py-2" {...extra} /></div>
  ) : (
    <label key={key} className="block text-sm font-medium text-slate-700">{label}{required && " *"}<input required={required} type={type} value={formulario[key]} onChange={(e) => setFormulario((actual) => ({ ...actual, [key]: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" {...extra} /></label>
  );

  return <section className="grid gap-5 lg:grid-cols-[minmax(300px,0.8fr)_1.2fr]">
    <form onSubmit={crear} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div><h2 className="text-xl font-bold text-[#173274]">Abrir cuenta de cliente</h2><p className="mt-1 text-sm text-slate-600">La cuenta queda con permisos de cliente y contraseña temporal. Al iniciar, deberá reemplazarla.</p></div>
      <label className="block text-sm font-medium text-slate-700">Tipo de cuenta *<select required value={formulario.tipo} onChange={(e) => setFormulario((actual) => ({ ...actual, tipo: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2"><option value="B2C">Particular (B2C)</option><option value="B2B">Empresa (B2B)</option></select></label>
      {campo("nombre", esB2B ? "Persona de contacto" : "Nombre y apellido", "text", true)}
      {campo("email", "Email", "email", true, { autoComplete: "email", autoCapitalize: "none" })}
      {campo("telefono", "Teléfono", "tel", true, { autoComplete: "tel" })}
      {esB2B && <div className="space-y-4 rounded-lg border border-sky-100 bg-sky-50 p-4"><h3 className="font-semibold text-[#173274]">Datos de la empresa</h3>{campo("empresa", "Razón social", "text", true, { autoComplete: "organization" })}{campo("cuit", "CUIT", "text", true, { inputMode: "numeric", maxLength: 13, placeholder: "20-12345678-6" })}{campo("direccion", "Dirección", "text", true, { autoComplete: "street-address" })}<div className="grid gap-3 sm:grid-cols-2">{campo("localidad", "Localidad")}{campo("provincia", "Provincia")}</div><p className="text-xs leading-5 text-slate-600">El CUIT debe tener 11 dígitos válidos. La cuenta empresa se crea con lista mayorista.</p></div>}
      {campo("password", "Contraseña temporal (12 caracteres o más)", "password", true, { minLength: 12, autoComplete: "new-password" })}
      {mensaje && <p role="status" className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900">{mensaje}</p>}
      <button disabled={cargando} className="w-full rounded-lg bg-[#243f8c] px-4 py-3 font-semibold text-white disabled:bg-slate-400">{cargando ? "Guardando…" : "Crear cuenta"}</button>
      <p className="text-xs leading-5 text-slate-500">El registro público sigue creando cuentas particulares. Las cuentas B2B se abren desde acá para que el equipo valide el CUIT.</p>
    </form>
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="border-b border-slate-200 p-5"><h2 className="font-bold text-slate-900">Clientes registrados</h2><p className="mt-1 text-sm text-slate-500">{clientes.length} cuenta(s)</p></div>
      {clientes.length ? <ul className="divide-y divide-slate-100">{clientes.map((cliente) => <li key={cliente._id || cliente.email} className="flex flex-wrap justify-between gap-2 px-5 py-4"><div><p className="font-semibold text-slate-900">{cliente.nombre} <span className={`ml-2 rounded-full px-2 py-0.5 text-xs ${cliente.tipo === "B2B" ? "bg-sky-100 text-sky-800" : "bg-slate-100 text-slate-700"}`}>{cliente.tipo || "B2C"}</span></p><p className="text-sm text-slate-600">{cliente.email} · {cliente.telefono}</p>{cliente.tipo === "B2B" && <p className="mt-1 text-xs text-slate-500">{[cliente.empresa, cliente.cuit, cliente.direccion, cliente.localidad, cliente.provincia].filter(Boolean).join(" · ")}</p>}</div><span className={`h-fit rounded-full px-3 py-1 text-xs font-semibold ${cliente.activo === false ? "bg-red-100 text-red-800" : "bg-green-100 text-green-800"}`}>{cliente.activo === false ? "Inactivo" : "Activo"}</span></li>)}</ul> : <p className="p-5 text-sm text-slate-600">Todavía no hay cuentas para mostrar.</p>}
    </div>
  </section>;
}
function PanelProveedores() {
  const [proveedores, setProveedores] = useState([]);
  const [formulario, setFormulario] = useState({ empresa: "", contacto: "", email: "", telefono: "", cuit: "", sitio_web: "", direccion: "", notas: "" });
  const [mensaje, setMensaje] = useState("");
  const [cargando, setCargando] = useState(false);
  const cargar = async () => {
    try { setProveedores(await solicitudAdmin("/proveedores/")); }
    catch (error) { setMensaje(error.message); }
  };
  useEffect(() => {
    let vigente = true;
    solicitudAdmin("/proveedores/").then((datos) => { if (vigente) setProveedores(datos); }).catch((error) => { if (vigente) setMensaje(error.message); });
    return () => { vigente = false; };
  }, []);
  const guardar = async (evento) => {
    evento.preventDefault(); setCargando(true); setMensaje("");
    try {
      await solicitudAdmin("/proveedores/", { method: "POST", body: JSON.stringify(formulario) });
      setMensaje("Proveedor guardado.");
      setFormulario({ empresa: "", contacto: "", email: "", telefono: "", cuit: "", sitio_web: "", direccion: "", notas: "" });
      await cargar();
    } catch (error) { setMensaje(error.message); }
    finally { setCargando(false); }
  };
  const desactivar = async (proveedor) => {
    if (!window.confirm(`¿Desactivar a ${proveedor.empresa}?`)) return;
    try { await solicitudAdmin(`/proveedores/${proveedor._id}`, { method: "DELETE" }); setMensaje("Proveedor desactivado."); await cargar(); }
    catch (error) { setMensaje(error.message); }
  };
  const campos = [["empresa", "Empresa *"], ["contacto", "Persona de contacto"], ["email", "Email"], ["telefono", "Teléfono"], ["cuit", "CUIT"], ["sitio_web", "Sitio web"], ["direccion", "Dirección"]];
  return <section className="grid gap-5 lg:grid-cols-[minmax(300px,0.8fr)_1.2fr]">
    <form onSubmit={guardar} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div><h2 className="text-xl font-bold text-[#173274]">Cargar proveedor</h2><p className="mt-1 text-sm text-slate-600">Ficha interna para organizar contactos y fuentes de productos; no crea un acceso al sistema.</p></div>
      <div className="grid gap-3 sm:grid-cols-2">{campos.map(([campo, etiqueta]) => <label key={campo} className="block text-sm font-medium text-slate-700">{etiqueta}<input required={campo === "empresa"} type={campo === "email" ? "email" : "text"} value={formulario[campo]} onChange={(e) => setFormulario((actual) => ({ ...actual, [campo]: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></label>)}</div>
      <label className="block text-sm font-medium text-slate-700">Notas<textarea rows={3} value={formulario.notas} onChange={(e) => setFormulario((actual) => ({ ...actual, notas: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
      {mensaje && <p role="status" className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900">{mensaje}</p>}
      <button disabled={cargando} className="w-full rounded-lg bg-[#243f8c] px-4 py-3 font-semibold text-white disabled:bg-slate-400">{cargando ? "Guardando…" : "Guardar proveedor"}</button>
    </form>
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"><div className="border-b border-slate-200 p-5"><h2 className="font-bold text-slate-900">Proveedores</h2><p className="mt-1 text-sm text-slate-500">{proveedores.length} ficha(s)</p></div>
      {proveedores.length ? <ul className="divide-y divide-slate-100">{proveedores.map((proveedor) => <li key={proveedor._id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4"><div><p className="font-semibold text-slate-900">{proveedor.empresa}</p><p className="text-sm text-slate-600">{[proveedor.contacto, proveedor.email, proveedor.telefono].filter(Boolean).join(" · ") || "Sin datos de contacto"}</p>{proveedor.sitio_web && <a className="text-sm text-[#243f8c] underline" href={proveedor.sitio_web.startsWith("http") ? proveedor.sitio_web : `https://${proveedor.sitio_web}`} target="_blank" rel="noreferrer">Abrir sitio</a>}</div>{proveedor.activo !== false && <div className="flex flex-wrap items-center gap-2"><a href={`/admin/cargar-producto?${new URLSearchParams({ proveedor: proveedor.empresa, sitio: proveedor.sitio_web ? (proveedor.sitio_web.startsWith("http") ? proveedor.sitio_web : `https://${proveedor.sitio_web}`) : "" })}`} className="rounded-lg border border-[#243f8c] px-3 py-2 text-sm font-semibold text-[#243f8c] hover:bg-blue-50">Cargar producto</a><button type="button" onClick={() => desactivar(proveedor)} className="rounded-lg border border-red-200 px-3 py-2 text-sm font-semibold text-red-700 hover:bg-red-50">Desactivar</button></div>}</li>)}</ul> : <p className="p-5 text-sm text-slate-600">Todavía no hay proveedores cargados.</p>}
    </div>
  </section>;
}

function PanelEnvios() {
  const [monto, setMonto] = useState("");
  const [activa, setActiva] = useState(false);
  const [configurada, setConfigurada] = useState(false);
  const [mensaje, setMensaje] = useState("");
  const [cargando, setCargando] = useState(false);
  useEffect(() => {
    let vigente = true;
    fetch(`${API_URL}/envios/tarifa`).then((respuesta) => respuesta.json()).then((datos) => {
      if (!vigente) return;
      setConfigurada(Boolean(datos.configurada));
      setActiva(Boolean(datos.activa));
      setMonto(datos.monto == null ? "" : String(datos.monto));
    }).catch(() => { if (vigente) setMensaje("No se pudo leer la tarifa actual."); });
    return () => { vigente = false; };
  }, []);
  const guardar = async (evento) => {
    evento.preventDefault(); setCargando(true); setMensaje("");
    try {
      const valor = Number(monto);
      if (!Number.isFinite(valor) || valor < 0) throw new Error("Ingresá una tarifa válida, igual o mayor que cero.");
      await solicitudAdmin("/envios/tarifa", { method: "PUT", body: JSON.stringify({ monto: valor, activa }) });
      setConfigurada(true); setMensaje(activa ? "Tarifa guardada. Ya aparece en el checkout y se suma al pedido." : "Tarifa guardada y desactivada. El checkout solo ofrecerá retiro.");
    } catch (error) { setMensaje(error.message); }
    finally { setCargando(false); }
  };
  return <section className="max-w-2xl rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
    <h2 className="text-xl font-bold text-[#173274]">Costo de envío</h2>
    <p className="mt-2 text-sm leading-6 text-slate-600">Configurá una tarifa fija por pedido. El monto se consulta y suma en el servidor; no se acepta el valor enviado por el navegador. Si todavía no definiste el precio, dejala desactivada.</p>
    <form onSubmit={guardar} className="mt-5 space-y-4">
      <label className="block text-sm font-semibold text-slate-700">Importe en pesos argentinos<input required type="number" min="0" step="0.01" value={monto} onChange={(e) => setMonto(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-3 text-lg" placeholder="Ej.: 4500" /></label>
      <label className="flex items-start gap-3 rounded-lg border border-slate-200 p-4"><input type="checkbox" checked={activa} onChange={(e) => setActiva(e.target.checked)} className="mt-1 h-4 w-4 accent-[#243f8c]" /><span><strong className="block text-sm text-slate-800">Ofrecer envío a domicilio</strong><span className="text-sm text-slate-600">Tarifa fija por pedido, editable cuando cambien tus costos.</span></span></label>
      <p className="text-xs text-slate-500">{configurada ? "Hay una tarifa guardada." : "Todavía no hay tarifa guardada."} La modalidad por zona o código postal puede agregarse cuando definamos esas reglas.</p>
      {mensaje && <p role="status" className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900">{mensaje}</p>}
      <button disabled={cargando} className="rounded-lg bg-[#243f8c] px-5 py-3 font-semibold text-white disabled:bg-slate-400">{cargando ? "Guardando…" : "Guardar tarifa"}</button>
    </form>
  </section>;
}

function PanelCompras() {
  const [compras, setCompras] = useState([]);
  const [proveedor, setProveedor] = useState("Impotools");
  const [comprobante, setComprobante] = useState("");
  const [lineas, setLineas] = useState("");
  const [mensaje, setMensaje] = useState(null);
  const [cargando, setCargando] = useState(false);

  const cargar = useCallback(async () => {
    try { setCompras(await solicitudAdmin("/compras/")); }
    catch (error) { setMensaje({ tipo: "error", texto: error.message }); }
  }, []);

  useEffect(() => {
    const id = window.setTimeout(cargar, 0);
    return () => window.clearTimeout(id);
  }, [cargar]);

  const recibirOrden = async (compra) => {
    if (!window.confirm(`¿Llegó la orden ${compra.numero}? Se suman ${compra.items.reduce((suma, item) => suma + item.cantidad, 0)} unidades al stock.`)) return;
    try {
      await solicitudAdmin(`/compras/ordenes/${compra._id}/recibir`, { method: "POST" });
      setMensaje({ tipo: "exito", texto: `Orden ${compra.numero} recibida: stock actualizado.` });
      await cargar();
    } catch (error) { setMensaje({ tipo: "error", texto: error.message }); }
  };

  // Agrega "CÓDIGO 1" al final (o suma una unidad si el código ya está).
  const agregarLinea = (producto) => {
    const codigo = String(producto.codigo || "").trim();
    if (!codigo) return;
    setLineas((actual) => {
      const filas = actual.split("\n").filter((f) => f.trim());
      const i = filas.findIndex((f) => f.trim().split(/[\s;,]+/)[0].toLowerCase() === codigo.toLowerCase());
      if (i >= 0) {
        const partes = filas[i].trim().split(/[\s;,]+/);
        partes[1] = String((Number(partes[1]) || 0) + 1);
        filas[i] = partes.join(" ");
      } else {
        filas.push(`${codigo} 1`);
      }
      return filas.join("\n");
    });
  };

  const leerLineas = () => {
    const items = [];
    const errores = [];
    lineas.split("\n").forEach((linea, indice) => {
      const texto = linea.trim();
      if (!texto) return;
      const partes = texto.split(/[\s;,]+/);
      const codigo = partes[0];
      const cantidad = Number(partes[1]);
      const costo = partes[2] !== undefined ? Number(String(partes[2]).replace("$", "")) : undefined;
      if (!codigo || !Number.isInteger(cantidad) || cantidad <= 0 || (costo !== undefined && !(costo >= 0))) {
        errores.push(indice + 1);
        return;
      }
      items.push(costo === undefined ? { codigo, cantidad } : { codigo, cantidad, costo_unitario: costo });
    });
    return { items, errores };
  };

  const enviar = async (evento) => {
    evento.preventDefault();
    const { items, errores } = leerLineas();
    if (errores.length) {
      setMensaje({ tipo: "error", texto: `Revisá las líneas ${errores.join(", ")}: van como CÓDIGO CANTIDAD (y opcional COSTO).` });
      return;
    }
    if (!items.length) {
      setMensaje({ tipo: "error", texto: "Cargá al menos un producto." });
      return;
    }
    setCargando(true);
    setMensaje(null);
    try {
      const compra = await solicitudAdmin("/compras/", {
        method: "POST",
        body: JSON.stringify({ proveedor, comprobante, items }),
      });
      const unidades = compra.items.reduce((suma, item) => suma + item.cantidad, 0);
      setMensaje({ tipo: "exito", texto: `Compra cargada: ${unidades} unidades sumadas al stock.` });
      setLineas("");
      setComprobante("");
      await cargar();
    } catch (error) {
      setMensaje({ tipo: "error", texto: error.message });
    } finally {
      setCargando(false);
    }
  };

  return <section className="grid gap-6 lg:grid-cols-[1fr_1.2fr]">
    <form onSubmit={enviar} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-bold text-slate-900">Cargar compra a proveedor</h2>
      <p className="text-sm text-slate-600">Cuando le comprás al proveedor, cargá acá lo que compraste y se suma al stock. Lo que vendiste a pedido se descuenta solo.</p>
      <label htmlFor="compra-proveedor" className="block text-sm font-medium text-slate-700">Proveedor</label>
      <div className="-mt-3"><BuscadorProveedor id="compra-proveedor" valor={proveedor} alCambiar={setProveedor} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></div>
      <label className="block text-sm font-medium text-slate-700">N° de comprobante (opcional)
        <input value={comprobante} onChange={(e) => setComprobante(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
      </label>
      <label htmlFor="compra-producto" className="block text-sm font-medium text-slate-700">Buscar y agregar producto</label>
      <div className="-mt-3"><BuscadorProducto id="compra-producto" estado="todos" alElegir={agregarLinea} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></div>
      <label className="block text-sm font-medium text-slate-700">Productos, uno por línea: CÓDIGO CANTIDAD COSTO
        <textarea value={lineas} onChange={(e) => setLineas(e.target.value)} rows={8} placeholder={"EMYH1350 10 6097.65\nEHGT979K 5"} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm" />
      </label>
      {mensaje && <p role={mensaje.tipo === "error" ? "alert" : "status"} className={`rounded-lg p-3 text-sm ${mensaje.tipo === "error" ? "bg-red-100 text-red-800" : "bg-green-100 text-green-800"}`}>{mensaje.texto}</p>}
      <button type="submit" disabled={cargando} className="w-full rounded-lg bg-[#173274] px-4 py-3 font-semibold text-white disabled:bg-slate-400">{cargando ? "Cargando…" : "Sumar al stock"}</button>
    </form>
    <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <h2 className="border-b border-slate-100 px-5 py-4 text-lg font-bold text-slate-900">Últimas compras</h2>
      {compras.length ? <ul className="divide-y divide-slate-100">{compras.map((compra) => <li key={compra._id} className="px-5 py-4 text-sm"><p className="font-semibold text-slate-900">{compra.tipo === "ORDEN" && <span className={`mr-2 rounded-full px-2 py-0.5 text-xs ${compra.estado === "PEDIDA" ? "bg-amber-100 text-amber-800" : compra.estado === "RECIBIDA" ? "bg-green-100 text-green-800" : "bg-slate-100 text-slate-600"}`}>{compra.numero} · {compra.estado === "PEDIDA" ? "Pedida" : compra.estado === "RECIBIDA" ? "Recibida" : "Anulada"}</span>}{compra.proveedor || "Proveedor"}{compra.comprobante ? ` · ${compra.comprobante}` : ""}</p><p className="text-slate-600">{new Date(compra.fecha).toLocaleString("es-AR")} · {compra.items.reduce((suma, item) => suma + item.cantidad, 0)} unidades{compra.total ? ` · $${Number(compra.total).toLocaleString("es-AR")}` : ""}</p><p className="mt-1 text-xs text-slate-500">{compra.items.map((item) => `${item.cantidad} x ${item.codigo}`).join(" · ")}</p>{compra.tipo === "ORDEN" && <p className="mt-2 flex flex-wrap gap-2">{compra.pedido_id && <a href={rutaPedirAProveedor(compra.pedido_id)} className="rounded border border-slate-300 px-2 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50">Pedido {String(compra.pedido_id).slice(-8).toUpperCase()}</a>}{compra.estado === "PEDIDA" && <button type="button" onClick={() => recibirOrden(compra)} className="rounded border border-green-600 px-2 py-1 text-xs font-semibold text-green-700 hover:bg-green-50">Marcar recibida (suma stock)</button>}</p>}</li>)}</ul> : <p className="p-5 text-sm text-slate-600">Todavía no cargaste compras.</p>}
    </div>
  </section>;
}
