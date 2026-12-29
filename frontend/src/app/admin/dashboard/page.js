"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import BandejaHoy from "../../../components/BandejaHoy";
import ResultadoMes from "../../../components/ResultadoMes";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const MUESTRA_PRODUCTOS = 20;

export default function AdminDashboard() {
  const [productos, setProductos] = useState([]);
  const [totalProductos, setTotalProductos] = useState(0);
  const [metricas, setMetricas] = useState(null);
  const [errorMetricas, setErrorMetricas] = useState("");
  const [loading, setLoading] = useState(true);
  const [nuevoProducto, setNuevoProducto] = useState({
    nombre: "",
    codigo: "",
    sku: "",
    precio: "",
    precio_mayorista: "",
    stock: "",
    categoria: "Herramientas",
    descripcion: ""
  });
  const [mensaje, setMensaje] = useState("");
  const [creando, setCreando] = useState(false);
  const router = useRouter();

  const cargarProductos = useCallback(async () => {
    const token = localStorage.getItem("token");
    try {
      const headers = { Authorization: `Bearer ${token}` };
      const [resProductos, resMetricas] = await Promise.all([
        // Sólo los últimos cargados: el listado completo está en "Productos y precios".
        fetch(`${API_URL}/productos/admin/listado?limite=${MUESTRA_PRODUCTOS}&orden=nuevos&facetas=false`, { headers }),
        fetch(`${API_URL}/admin/dashboard`, { headers })
      ]);
      const dataProductos = await resProductos.json().catch(() => ({}));
      if (!resProductos.ok) {
        throw new Error(dataProductos.detail || "No se pudieron cargar los productos.");
      }
      setProductos(Array.isArray(dataProductos.items) ? dataProductos.items : []);
      setTotalProductos(Number(dataProductos.total) || 0);

      const dataMetricas = await resMetricas.json().catch(() => ({}));
      if (resMetricas.ok) {
        setMetricas(dataMetricas);
        setErrorMetricas("");
      } else {
        setMetricas(null);
        setErrorMetricas(dataMetricas.detail || "No se pudieron cargar las métricas.");
      }
    } catch (err) {
      setMensaje(`❌ ${err.message || "No se pudieron cargar los productos."}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const role = localStorage.getItem("userRole") || localStorage.getItem("userTipo");
    if (!role || role.toUpperCase() !== "ADMIN") {
      router.replace("/login");
      return;
    }
    const request = window.setTimeout(() => cargarProductos(), 0);
    return () => window.clearTimeout(request);
  }, [cargarProductos, router]);

  const handleCargarProducto = async (e) => {
    e.preventDefault();
    setMensaje("");
    const token = localStorage.getItem("token");
    const precio = Number(nuevoProducto.precio);
    const precioMayorista = nuevoProducto.precio_mayorista === "" ? null : Number(nuevoProducto.precio_mayorista);
    const stock = Number(nuevoProducto.stock);

    if (
      !nuevoProducto.nombre.trim() ||
      !nuevoProducto.codigo.trim() ||
      nuevoProducto.precio === "" ||
      nuevoProducto.stock === "" ||
      !Number.isFinite(precio) ||
      precio < 0 ||
      (precioMayorista !== null && (!Number.isFinite(precioMayorista) || precioMayorista < 0)) ||
      !Number.isInteger(stock) ||
      stock < 0
    ) {
      setMensaje("❌ Completá los campos obligatorios con un precio y stock válidos.");
      return;
    }

    if (!token) {
      setMensaje("❌ La sesión venció. Iniciá sesión nuevamente.");
      return;
    }

    setCreando(true);

    try {
      const res = await fetch(`${API_URL}/productos/`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          nombre: nuevoProducto.nombre.trim(),
          codigo: nuevoProducto.codigo.trim(),
          sku: nuevoProducto.sku.trim() || nuevoProducto.codigo.trim().toUpperCase(),
          precio,
          precio_mayorista: precioMayorista,
          stock,
          categoria: nuevoProducto.categoria,
          descripcion: nuevoProducto.descripcion.trim()
        })
      });

      if (res.ok) {
        setMensaje("✅ ¡Producto cargado con éxito!");
        setNuevoProducto({ nombre: "", codigo: "", sku: "", precio: "", precio_mayorista: "", stock: "", categoria: "Herramientas", descripcion: "" });
        await cargarProductos();
      } else {
        const data = await res.json();
        throw new Error(data.detail || "Error al cargar");
      }
    } catch (err) {
      setMensaje(`❌ ${err.message}`);
    } finally {
      setCreando(false);
    }
  };

  const guardarPrecioMayorista = async (producto) => {
    const token = localStorage.getItem("token");
    const valor = producto.precio_mayorista === "" || producto.precio_mayorista == null
      ? null
      : Number(producto.precio_mayorista);
    if (valor !== null && (!Number.isFinite(valor) || valor < 0)) {
      setMensaje("❌ Ingresá un precio mayorista válido o dejalo vacío para usar el minorista.");
      return;
    }
    if (!token) {
      setMensaje("❌ La sesión venció. Iniciá sesión nuevamente.");
      return;
    }
    setCreando(true);
    try {
      const respuesta = await fetch(`${API_URL}/productos/precio-mayorista/${encodeURIComponent(producto.codigo)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ precio_mayorista: valor }),
      });
      const datos = await respuesta.json().catch(() => ({}));
      if (!respuesta.ok) throw new Error(datos.detail || "No se pudo guardar el precio mayorista.");
      setMensaje("✅ Precio mayorista actualizado.");
      await cargarProductos();
    } catch (error) {
      setMensaje(`❌ ${error.message}`);
    } finally {
      setCreando(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#f5f7fa] p-4 sm:p-6">
      <div className="max-w-5xl mx-auto bg-white p-6 rounded-xl border border-slate-200">
        <h1 className="text-3xl font-bold mb-6">Panel de administración</h1>

        <BandejaHoy />

        <section aria-labelledby="titulo-resumen" className="mb-8">
          <h2 id="titulo-resumen" className="mb-3 text-xl font-bold text-slate-900">Resumen</h2>
          {errorMetricas && <p role="status" className="mb-3 rounded bg-yellow-50 p-3 text-yellow-800">{errorMetricas}</p>}
          {metricas && (
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
              {[
                { etiqueta: "Facturación", valor: Number(metricas.facturacion || 0).toLocaleString("es-AR", { style: "currency", currency: "ARS" }) },
                { etiqueta: "Productos", valor: Number(metricas.productos || 0).toLocaleString("es-AR") },
                { etiqueta: "Clientes", valor: Number(metricas.clientes || 0).toLocaleString("es-AR") },
                { etiqueta: "Pedidos", valor: Number(metricas.pedidos || 0).toLocaleString("es-AR") },
                { etiqueta: "Pedidos pagados", valor: Number(metricas.pedidos_pagados || 0).toLocaleString("es-AR") },
                { etiqueta: "Pedidos pendientes", valor: Number(metricas.pedidos_pendientes || 0).toLocaleString("es-AR") },
                { etiqueta: "Productos con stock crítico", valor: Number(metricas.stock_critico || 0).toLocaleString("es-AR") }
              ].map((tarjeta) => (
                <article key={tarjeta.etiqueta} className="rounded-lg border border-gray-200 bg-gray-50 p-4 shadow-sm">
                  <h2 className="text-sm font-medium text-gray-600">{tarjeta.etiqueta}</h2>
                  <p className="mt-2 text-2xl font-bold text-gray-900">{tarjeta.valor}</p>
                </article>
              ))}
            </div>
          )}
        </section>
        
        <ResultadoMes />

        <div className="mb-8 flex flex-wrap gap-2" aria-label="Accesos rápidos">
          <Link href="/admin/productos" className="btn btn-primario btn-sm">Editar productos y precios</Link>
          <Link href="/admin/pedidos" className="btn btn-secundario btn-sm">Ver pedidos</Link>
          <Link href="/admin/presupuestos" className="btn btn-secundario btn-sm">Armar presupuesto</Link>
          <Link href="/admin/configuracion" className="btn btn-secundario btn-sm">WhatsApp y videos</Link>
        </div>

        <div className="mb-8">
          <h2 className="text-xl font-semibold mb-4">Cargar nuevo producto</h2>
          {mensaje && <p role={mensaje.includes("❌") ? "alert" : "status"} aria-live="polite" className={`mb-4 ${mensaje.includes("✅") ? "text-green-600" : "text-red-600"}`}>{mensaje}</p>}
          <form onSubmit={handleCargarProducto} className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <input
              id="dashboard-nombre"
              type="text"
              aria-label="Nombre del producto"
              placeholder="Nombre del producto"
              value={nuevoProducto.nombre}
              onChange={(e) => setNuevoProducto({ ...nuevoProducto, nombre: e.target.value })}
              required
              className="border p-2 rounded"
            />
            <input
              id="dashboard-codigo"
              type="text"
              aria-label="Código del producto"
              placeholder="Código (ej.: AMO001)"
              value={nuevoProducto.codigo}
              onChange={(e) => setNuevoProducto({ ...nuevoProducto, codigo: e.target.value })}
              required
              className="border p-2 rounded"
            />
            <input
              id="dashboard-sku"
              type="text"
              aria-label="SKU del producto (opcional)"
              placeholder="SKU (opcional; se usa el código si queda vacío)"
              value={nuevoProducto.sku}
              onChange={(e) => setNuevoProducto({ ...nuevoProducto, sku: e.target.value })}
              className="border p-2 rounded"
            />
            <input
              id="dashboard-precio"
              type="number"
              aria-label="Precio en pesos argentinos"
              placeholder="Precio"
              value={nuevoProducto.precio}
              onChange={(e) => setNuevoProducto({ ...nuevoProducto, precio: e.target.value })}
              required
              min="0"
              step="0.01"
              className="border p-2 rounded"
            />
            <input
              id="dashboard-precio-mayorista"
              type="number"
              aria-label="Precio mayorista B2B opcional"
              placeholder="Precio mayorista B2B (opcional)"
              value={nuevoProducto.precio_mayorista}
              onChange={(e) => setNuevoProducto({ ...nuevoProducto, precio_mayorista: e.target.value })}
              min="0"
              step="0.01"
              className="border p-2 rounded"
            />
            <input
              id="dashboard-stock"
              type="number"
              aria-label="Stock disponible"
              placeholder="Stock"
              value={nuevoProducto.stock}
              onChange={(e) => setNuevoProducto({ ...nuevoProducto, stock: e.target.value })}
              required
              min="0"
              step="1"
              className="border p-2 rounded"
            />
            <select
              id="dashboard-categoria"
              aria-label="Categoría del producto"
              value={nuevoProducto.categoria}
              onChange={(e) => setNuevoProducto({ ...nuevoProducto, categoria: e.target.value })}
              className="border p-2 rounded"
            >
              <option>Herramientas</option>
              <option>Lubricantes</option>
              <option>Neumáticos</option>
              <option>Repuestos</option>
            </select>
            <textarea
              id="dashboard-descripcion"
              aria-label="Descripción del producto"
              placeholder="Descripción del producto"
              value={nuevoProducto.descripcion}
              onChange={(e) => setNuevoProducto({ ...nuevoProducto, descripcion: e.target.value })}
              rows="3"
              className="border p-2 rounded md:col-span-2"
            />
            <button type="submit" disabled={creando} className="btn btn-primario md:col-span-2">
              {creando ? "Guardando..." : "Cargar producto"}
            </button>
          </form>
        </div>

        <div>
          <h2 className="text-xl font-semibold mb-1">Productos cargados</h2>
          <p className="mb-4 text-sm text-gray-500">
            Últimos {Math.min(MUESTRA_PRODUCTOS, productos.length)} de {totalProductos.toLocaleString("es-AR")}. Para buscar y editar todos, usá{" "}
            <Link href="/admin/productos" className="font-semibold text-[#243f8c] underline">Productos y precios</Link>.
          </p>
          {loading ? (
            <p>Cargando…</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full border">
                <thead>
                  <tr className="bg-gray-200">
                    <th className="border p-2">Código</th>
                    <th className="border p-2">Nombre</th>
                    <th className="border p-2">Precio</th>
                    <th className="border p-2">Precio B2B</th>
                    <th className="border p-2">Stock</th>
                    <th className="border p-2">Categoría</th>
                  </tr>
                </thead>
                <tbody>
                  {productos.map((p) => (
                    <tr key={p._id || p.codigo} className="text-center">
                      <td className="border p-2">{p.codigo}</td>
                      <td className="border p-2">{p.nombre}</td>
                      <td className="border p-2">{Number(p.precio || 0).toLocaleString("es-AR", { style: "currency", currency: "ARS" })}</td>
                      <td className="border p-2">
                        <div className="flex min-w-48 items-center gap-2">
                          <input type="number" min="0" step="0.01" aria-label={`Precio mayorista de ${p.nombre}`} placeholder="Usar minorista" value={p.precio_mayorista ?? ""} onChange={(e) => setProductos((actuales) => actuales.map((item) => item.codigo === p.codigo ? { ...item, precio_mayorista: e.target.value } : item))} className="w-32 rounded border p-2" />
                          <button type="button" onClick={() => guardarPrecioMayorista(p)} disabled={creando} className="rounded bg-[#243f8c] px-3 py-2 text-xs font-semibold text-white disabled:bg-gray-400">Guardar</button>
                        </div>
                      </td>
                      <td className="border p-2">{p.stock}</td>
                      <td className="border p-2">{p.categoria}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

      </div>
    </div>
  );
}
