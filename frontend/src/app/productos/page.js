"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { filtrarProductos } from "../../lib/catalogo.mjs";
import { API_URL, authFetch, getCurrentUser } from "../../lib/api";
import ImagenProducto from "../../lib/ImagenProducto";

export default function ProductosPage() {
  return (
    <Suspense fallback={<main style={{ padding: "24px" }}>Cargando catálogo...</main>}>
      <CatalogoProductos />
    </Suspense>
  );
}

function CatalogoProductos() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [productos, setProductos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [busqueda, setBusqueda] = useState(() => searchParams.get("buscar") || "");
  const [categoria, setCategoria] = useState(() => searchParams.get("categoria") || "");
  const [soloConStock, setSoloConStock] = useState(false);
  const [orden, setOrden] = useState("relevancia");
  const [agregandoCodigo, setAgregandoCodigo] = useState("");
  const [mensaje, setMensaje] = useState(null);

  useEffect(() => {
    const controlador = new AbortController();

    const usuario = getCurrentUser();
    const headers = usuario?.token ? { Authorization: `Bearer ${usuario.token}` } : undefined;
    fetch(`${API_URL}/productos/`, { headers, signal: controlador.signal })
      .then(async (respuesta) => {
        if (!respuesta.ok) {
          throw new Error("No se pudieron obtener los productos");
        }
        return respuesta.json();
      })
      .then((datos) => setProductos(datos))
      .catch((error) => {
        if (error.name !== "AbortError") {
          console.error("Error cargando productos:", error);
          setError("No se pudieron cargar los productos.");
        }
      })
      .finally(() => {
        if (!controlador.signal.aborted) setCargando(false);
      });

    return () => controlador.abort();
  }, []);

  const categorias = useMemo(
    () =>
      [...new Set(productos.map((producto) => producto.categoria).filter(Boolean))]
        .sort((a, b) => a.localeCompare(b, "es")),
    [productos]
  );

  const productosFiltrados = useMemo(
    () => filtrarProductos(productos, { busqueda, categoria, soloConStock, orden }),
    [busqueda, categoria, orden, productos, soloConStock]
  );

  async function agregarAlCarrito(producto) {
    const usuario = getCurrentUser();
    if (!usuario) {
      router.push("/login");
      return;
    }

    setAgregandoCodigo(producto.codigo);
    setMensaje(null);

    try {
      const respuesta = await authFetch(`${API_URL}/carrito/agregar`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          cliente_email: usuario.email,
          codigo_producto: producto.codigo,
          cantidad: 1,
        }),
      });
      const datos = await respuesta.json();

      if (!respuesta.ok) {
        throw new Error(datos.detail || "No se pudo agregar el producto.");
      }

      setMensaje({
        tipo: "exito",
        texto: `${producto.nombre} se agregó al carrito.`,
      });
    } catch (error) {
      setMensaje({
        tipo: "error",
        texto: error.message || "No se pudo agregar el producto.",
      });
    } finally {
      setAgregandoCodigo("");
    }
  }

  return (
    <main
      style={{
        minHeight: "100vh",
        padding: "clamp(24px, 5vw, 50px) clamp(16px, 5vw, 60px)",
        background: "#f7f7f7",
      }}
    >
      <div
        style={{
          maxWidth: "1200px",
          margin: "0 auto",
        }}
      >
        <nav aria-label="Navegación" style={{ marginBottom: "24px" }}>
          <Link href="/" style={{ color: "#475467", textDecoration: "none" }}>
            Inicio
          </Link>
          <span aria-hidden="true" style={{ margin: "0 10px", color: "#98a2b3" }}>
            /
          </span>
          <span aria-current="page" style={{ color: "#111827", fontWeight: 600 }}>
            Productos
          </span>
          <Link
            href="/carrito"
            style={{ float: "right", color: "#111827", fontWeight: 700 }}
          >
            Ver carrito
          </Link>
        </nav>

        <div style={{ marginBottom: "40px" }}>
          <p
            style={{
              color: "#667085",
              fontSize: "14px",
              fontWeight: "700",
              letterSpacing: "2px",
              marginBottom: "10px",
            }}
          >
            RAPEL • TANDIL
          </p>

          <h1
            style={{
              fontSize: "42px",
              fontWeight: "800",
              margin: 0,
              color: "#111827",
            }}
          >
            Productos
          </h1>

          <p
            style={{
              marginTop: "12px",
              color: "#667085",
              fontSize: "18px",
            }}
          >
            Herramientas, lubricantes, neumáticos y repuestos.
          </p>
        </div>

        <section
          aria-label="Buscar y filtrar productos"
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
            alignItems: "end",
            gap: "16px",
            padding: "20px",
            marginBottom: "24px",
            background: "white",
            border: "1px solid #e5e7eb",
            borderRadius: "12px",
          }}
        >
          <label style={{ display: "grid", gap: "7px", color: "#344054", fontWeight: 600 }}>
            Buscar
            <input
              type="search"
              value={busqueda}
              onChange={(event) => setBusqueda(event.target.value)}
              placeholder="Nombre, marca o código"
              style={{
                width: "100%",
                boxSizing: "border-box",
                padding: "11px 12px",
                border: "1px solid #d0d5dd",
                borderRadius: "8px",
                font: "inherit",
              }}
            />
          </label>

          <label style={{ display: "grid", gap: "7px", color: "#344054", fontWeight: 600 }}>
            Categoría
            <select
              value={categoria}
              onChange={(event) => setCategoria(event.target.value)}
              style={{
                width: "100%",
                boxSizing: "border-box",
                padding: "11px 12px",
                border: "1px solid #d0d5dd",
                borderRadius: "8px",
                background: "white",
                font: "inherit",
              }}
            >
              <option value="">Todas las categorías</option>
              {categorias.map((nombre) => (
                <option key={nombre} value={nombre}>
                  {nombre}
                </option>
              ))}
            </select>
          </label>

          <label style={{ display: "grid", gap: "7px", color: "#344054", fontWeight: 600 }}>
            Ordenar por
            <select
              value={orden}
              onChange={(event) => setOrden(event.target.value)}
              style={{
                width: "100%",
                boxSizing: "border-box",
                padding: "11px 12px",
                border: "1px solid #d0d5dd",
                borderRadius: "8px",
                background: "white",
                font: "inherit",
              }}
            >
              <option value="relevancia">Relevancia</option>
              <option value="precio-asc">Precio: menor a mayor</option>
              <option value="precio-desc">Precio: mayor a menor</option>
              <option value="nombre">Nombre: A a Z</option>
            </select>
          </label>

          <label
            style={{
              display: "flex",
              alignItems: "center",
              gap: "9px",
              minHeight: "44px",
              color: "#344054",
            }}
          >
            <input
              type="checkbox"
              checked={soloConStock}
              onChange={(event) => setSoloConStock(event.target.checked)}
            />
            Mostrar solo disponibles
          </label>
        </section>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
            marginBottom: "18px",
            color: "#475467",
          }}
        >
          <p aria-live="polite" style={{ margin: 0 }}>
            {productosFiltrados.length} {productosFiltrados.length === 1 ? "producto" : "productos"}
          </p>
          {(busqueda || categoria || soloConStock || orden !== "relevancia") && (
            <button
              type="button"
              onClick={() => {
                setBusqueda("");
                setCategoria("");
                setSoloConStock(false);
                setOrden("relevancia");
              }}
              style={{
                padding: "8px 12px",
                border: "1px solid #d0d5dd",
                borderRadius: "8px",
                background: "white",
                cursor: "pointer",
              }}
            >
              Limpiar filtros
            </button>
          )}
        </div>

        {mensaje && (
          <p
            role={mensaje.tipo === "error" ? "alert" : "status"}
            style={{
              padding: "12px 16px",
              marginBottom: "20px",
              borderRadius: "8px",
              background: mensaje.tipo === "error" ? "#fff1f2" : "#ecfdf3",
              color: mensaje.tipo === "error" ? "#b42318" : "#027a48",
            }}
          >
            {mensaje.texto}
          </p>
        )}

        {cargando && (
          <div
            style={{
              background: "white",
              padding: "30px",
              borderRadius: "12px",
            }}
          >
            Cargando productos...
          </div>
        )}

        {error && (
          <div
            style={{
              background: "#fff1f2",
              color: "#b42318",
              padding: "20px",
              borderRadius: "12px",
              marginBottom: "25px",
            }}
          >
            {error}
          </div>
        )}

        {!cargando && !error && (
          <div
            style={{
              display: "grid",
              gridTemplateColumns:
                "repeat(auto-fill, minmax(260px, 1fr))",
              gap: "25px",
            }}
          >
            {productosFiltrados.map((producto) => (
              <article
                key={producto._id}
                style={{
                  background: "white",
                  borderRadius: "14px",
                  overflow: "hidden",
                  border: "1px solid #e5e7eb",
                  boxShadow:
                    "0 4px 12px rgba(0,0,0,0.05)",
                }}
              >
                <div
                  style={{
                    height: "220px",
                    position: "relative",
                    background: "#f3f4f6",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    overflow: "hidden",
                  }}
                >
                  <ImagenProducto
                    src={producto.imagen}
                    alt={producto.nombre}
                    sizes="(max-width: 640px) 100vw, (max-width: 1200px) 50vw, 33vw"
                  />
                </div>

                <div style={{ padding: "22px" }}>
                  <p
                    style={{
                      color: "#667085",
                      fontSize: "13px",
                      marginBottom: "8px",
                    }}
                  >
                    {producto.marca || "RAPEL"}
                  </p>

                  <h2
                    style={{
                      fontSize: "20px",
                      fontWeight: "700",
                      color: "#111827",
                      margin: "0 0 10px",
                    }}
                  >
                    {producto.nombre}
                  </h2>

                  <p
                    style={{
                      color: "#667085",
                      fontSize: "14px",
                      minHeight: "40px",
                    }}
                  >
                    {producto.descripcion || "Producto RAPEL"}
                  </p>

                  {producto.precio_tipo === "MAYORISTA" && (
                    <p className="mb-1 text-sm font-semibold text-[#28499a]">Precio mayorista</p>
                  )}
                  <p
                    style={{
                      color: "#111827",
                      fontSize: "24px",
                      fontWeight: "800",
                      marginTop: "18px",
                    }}
                  >
                    $
                    {Number(
                      producto.precio || 0
                    ).toLocaleString("es-AR")}
                  </p>

                  <p
                    style={{
                      fontSize: "13px",
                      color:
                        producto.stock > 0
                          ? "#027a48"
                          : "#b42318",
                      marginTop: "8px",
                    }}
                  >
                    {producto.stock > 0
                      ? `Stock disponible: ${producto.stock}`
                      : "Sin stock"}
                  </p>

                  <Link
                    href={`/productos/${encodeURIComponent(producto.codigo)}`}
                    style={{
                      display: "block",
                      width: "100%",
                      boxSizing: "border-box",
                      marginTop: "18px",
                      padding: "12px",
                      borderRadius: "8px",
                      background: "#000",
                      color: "#fff",
                      fontWeight: "700",
                      textAlign: "center",
                      textDecoration: "none",
                    }}
                  >
                    Ver producto
                  </Link>

                  <button
                    type="button"
                    onClick={() => agregarAlCarrito(producto)}
                    disabled={Number(producto.stock) <= 0 || agregandoCodigo === producto.codigo}
                    style={{
                      display: "block",
                      width: "100%",
                      marginTop: "10px",
                      padding: "12px",
                      border: "1px solid #111827",
                      borderRadius: "8px",
                      background: Number(producto.stock) > 0 ? "white" : "#f2f4f7",
                      color: Number(producto.stock) > 0 ? "#111827" : "#667085",
                      fontWeight: 700,
                      cursor: Number(producto.stock) > 0 ? "pointer" : "not-allowed",
                    }}
                  >
                    {Number(producto.stock) <= 0
                      ? "Sin stock"
                      : agregandoCodigo === producto.codigo
                        ? "Agregando..."
                        : "Agregar al carrito"}
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}

        {!cargando && !error && productosFiltrados.length === 0 && (
          <div
            style={{
              padding: "44px 24px",
              borderRadius: "12px",
              background: "white",
              textAlign: "center",
              color: "#475467",
            }}
          >
            <h2 style={{ margin: "0 0 8px", color: "#111827" }}>
              No encontramos productos
            </h2>
            <p style={{ margin: 0 }}>Probá con otro nombre, código o categoría.</p>
          </div>
        )}
      </div>
    </main>
  );
}
