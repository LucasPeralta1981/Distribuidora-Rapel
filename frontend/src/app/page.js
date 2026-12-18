"use client";
import Link from "next/link";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { API_URL, authFetch, getCurrentUser } from "../lib/api";
import ImagenProducto from "../lib/ImagenProducto";
import OfertasCarrusel from "../lib/OfertasCarrusel";
import { disponible } from "../lib/stock";

function suscribirCambiosDeSesion(callback) {
  if (typeof window === "undefined") return () => {};
  window.addEventListener("storage", callback);
  return () => window.removeEventListener("storage", callback);
}

function obtenerSesion() {
  const usuario = getCurrentUser();
  return usuario ? JSON.stringify(usuario) : null;
}

// Funciones de API
async function fetchProductosDestacados(signal) {
  const usuario = getCurrentUser();
  const headers = usuario?.token ? { Authorization: `Bearer ${usuario.token}` } : undefined;
  const response = await fetch(`${API_URL}/productos/destacados`, { headers, signal });
  if (!response.ok) throw new Error("Error al cargar productos");

  const productos = await response.json();
  if (!Array.isArray(productos)) throw new Error("Respuesta de catálogo inválida");
  return productos;
}

async function agregarAlCarrito(email, codigo) {
  try {
    const response = await authFetch(`${API_URL}/carrito/agregar`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cliente_email: email, codigo_producto: codigo, cantidad: 1 }),
    });
    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || "Error al agregar al carrito");
    }
    return await response.json();
  } catch (error) {
    console.error("Error agregando al carrito:", error);
    throw error;
  }
}

// ==========================================
// COMPONENTE PRINCIPAL
// ==========================================
export default function Home() {
  const router = useRouter();
  const [productos, setProductos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorProductos, setErrorProductos] = useState(false);
  const [agregandoCodigo, setAgregandoCodigo] = useState("");
  const [mensajeCarrito, setMensajeCarrito] = useState(null);
  const sesion = useSyncExternalStore(
    suscribirCambiosDeSesion,
    obtenerSesion,
    () => null
  );
  const user = sesion ? JSON.parse(sesion) : null;

  useEffect(() => {
    let activa = true;
    const controlador = new AbortController();
    const timeoutId = window.setTimeout(() => controlador.abort(), 8000);

    fetchProductosDestacados(controlador.signal)
      .then((data) => {
        if (activa) setProductos(data);
      })
      .catch((error) => {
        if (!activa) return;
        if (error.name !== "AbortError") {
          console.error("Error fetching productos:", error);
        }
        setErrorProductos(true);
      })
      .finally(() => {
        window.clearTimeout(timeoutId);
        if (activa) setLoading(false);
      });

    return () => {
      activa = false;
      window.clearTimeout(timeoutId);
      controlador.abort();
    };
  }, []);

  // Manejar agregar al carrito
  const handleAgregarAlCarrito = async (producto) => {
    if (!user) {
      router.push("/login");
      return;
    }

    setAgregandoCodigo(producto.codigo);
    setMensajeCarrito(null);
    try {
      await agregarAlCarrito(user.email, producto.codigo);
      setMensajeCarrito({
        tipo: "exito",
        texto: `${producto.nombre} se agregó al carrito.`,
      });
    } catch (error) {
      setMensajeCarrito({
        tipo: "error",
        texto: error.message || "No se pudo agregar el producto.",
      });
    } finally {
      setAgregandoCodigo("");
    }
  };

  // Manejar Logout
  const handleLogout = () => {
    if (typeof window !== "undefined") {
      localStorage.removeItem("token");
      localStorage.removeItem("userRole");
      localStorage.removeItem("userTipo");
      localStorage.removeItem("userCustomerType");
      localStorage.removeItem("userName");
      localStorage.removeItem("userEmail");
      window.location.reload(); // Recargar para limpiar estado
    }
  };

  return (
    <main className="min-h-screen bg-[#eef3f8]">
      {/* HEADER */}
      <header className="bg-[var(--rapel-negro)] text-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-4 sm:px-6 md:flex-row md:items-center md:justify-between md:gap-6">
          <div className="shrink-0">
            <Link href="/" className="inline-flex rounded focus-visible:outline-offset-4" aria-label="RAPEL, repuestos, accesorios y herramientas, inicio">
              <span className="relative block h-[82px] w-[156px] overflow-hidden">
                <Image
                  src="/rapel-logo.png"
                  alt=""
                  fill
                  priority
                  sizes="156px"
                  className="object-cover object-center"
                />
              </span>
            </Link>
          </div>

          <nav aria-label="Navegación principal" className="flex flex-wrap items-center gap-x-4 gap-y-3 text-sm">
            <Link href="/" className="hover:text-[#62c2df]">Inicio</Link>
            <Link href="/productos" className="hover:text-[#62c2df]">Productos</Link>
            <Link href="/pedidos" className="hover:text-[#62c2df]">Mis pedidos</Link>

            {/* Botón Carrito */}
            <Link
              href="/carrito"
              className="rounded-lg bg-[#62c2df] px-4 py-2 font-semibold text-[#07101d] transition hover:bg-[#8ad8ed]"
            >
              🛒 Carrito
            </Link>

            {/* Sección de Usuario (Login/Logout) */}
            {user ? (
              <div className="flex items-center gap-4 border-l border-gray-700 pl-6">
                <span className="max-w-full truncate text-sm text-gray-300 sm:max-w-[16rem]">
                  Hola, <span className="font-bold text-white">{user.email}</span>
                  {user.role === "ADMIN" && (
                    <span className="ml-2 rounded bg-yellow-500 px-2 py-0.5 text-xs font-bold text-black">
                      ADMIN
                    </span>
                  )}
                </span>
                
                {/* Enlace a Admin si es admin */}
                {user.role === "ADMIN" && (
                  <Link href="/admin/pedidos" className="text-sm text-yellow-400 hover:text-yellow-300 font-semibold">
                    Panel Admin
                  </Link>
                )}
                {user.role === "ADMIN" && (
                  <Link href="/admin/ofertas" className="text-sm text-yellow-400 hover:text-yellow-300 font-semibold">
                    Ofertas
                  </Link>
                )}

                <button
                  onClick={handleLogout}
                  className="text-sm text-red-400 hover:text-red-300 font-medium"
                >
                  Salir
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                className="rounded-lg bg-[#62c2df] px-4 py-2 font-semibold text-[#07101d] transition hover:bg-[#8ad8ed]"
              >
                Iniciar Sesión
              </Link>
            )}
          </nav>
        </div>
      </header>

      {/* OFERTAS DEL DÍA (se oculta sola si no hay ofertas o el backend no responde) */}
      <OfertasCarrusel />

      {mensajeCarrito && (
        <div className="mx-auto w-full max-w-7xl px-4 pt-4 sm:px-6">
          <div
            role={mensajeCarrito.tipo === "error" ? "alert" : "status"}
            className={`rounded-lg p-4 ${mensajeCarrito.tipo === "error" ? "bg-red-100 text-red-800" : "bg-green-100 text-green-800"}`}
          >
            <p>{mensajeCarrito.texto}</p>
            {mensajeCarrito.tipo === "exito" && (
              <Link href="/carrito" className="mt-2 inline-block font-semibold underline">
                Ver carrito
              </Link>
            )}
          </div>
        </div>
      )}

      {/* HERO */}
      <section className="relative isolate overflow-hidden bg-[#0b1a3d]">
        <Image
          src="/almacen_emtop.webp"
          alt=""
          fill
          priority
          sizes="100vw"
          className="-z-20 object-cover object-center"
        />
        <div aria-hidden="true" className="absolute inset-0 -z-10 bg-gradient-to-r from-[#07101d]/90 via-[#0f2257]/80 to-[#28499a]/55" />
        <div className="mx-auto grid max-w-7xl items-center gap-10 px-6 py-16 sm:py-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
          <div className="max-w-3xl">
            <p className="mb-4 text-sm font-semibold uppercase tracking-widest text-[#8ad8ed]">
              RAPEL • Tandil
            </p>
            <h2 className="text-4xl font-bold leading-tight text-white drop-shadow sm:text-5xl">
              Herramientas, lubricantes,
              <br />
              neumáticos y repuestos
            </h2>
            <p className="mt-6 text-lg text-slate-100">
              Todo lo que necesitás para tu vehículo, taller o empresa.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:gap-4">
              <Link href="/productos" className="rounded-lg bg-[#28499a] px-6 py-3 text-center font-semibold text-white ring-1 ring-white/30 transition hover:bg-[#1b3474]">
                Ver productos
              </Link>
              <Link href="/pedidos" className="rounded-lg border border-white/70 bg-white px-6 py-3 text-center font-semibold text-gray-900 hover:bg-gray-100">
                Mis pedidos
              </Link>
            </div>

            <form action="/productos" method="get" role="search" className="mt-6 flex max-w-xl flex-col gap-3 sm:flex-row">
              <label htmlFor="buscar-productos" className="sr-only">
                Buscar por nombre, marca o código
              </label>
              <input
                id="buscar-productos"
                name="buscar"
                type="search"
                placeholder="¿Qué repuesto estás buscando?"
                className="min-w-0 flex-1 rounded-lg border border-gray-300 bg-white px-4 py-3 text-gray-900"
              />
              <button
                type="submit"
                className="rounded-lg bg-[#168fb7] px-5 py-3 font-semibold text-white transition hover:bg-[#117697]"
              >
                Buscar
              </button>
            </form>
          </div>

          {/* BANNER INSTITUCIONAL (completo, sin recortar) */}
          <div className="relative aspect-[1377/768] w-full overflow-hidden rounded-2xl shadow-2xl ring-1 ring-white/20">
            <Image
              src="/portada-rapel.webp"
              alt="R.A.P.E.L, soluciones para su actividad: repuestos, herramientas, neumáticos Dunlop y Chaoyang, y aceites"
              fill
              sizes="(max-width: 1024px) 100vw, 640px"
              className="object-contain"
            />
          </div>
        </div>
      </section>

      {/* CATEGORÍAS */}
      <section className="mx-auto max-w-7xl px-6 py-16">
        <h2 className="text-3xl font-bold text-gray-900">Categorías</h2>
        <p className="mt-2 text-gray-600">Encontrá rápidamente lo que necesitás.</p>
        <div className="mt-8 grid gap-6 md:grid-cols-4">
          <Category title="Herramientas" description="Herramientas profesionales" />
          <Category title="Lubricantes" description="Aceites y productos para mantenimiento" />
          <Category title="Neumáticos" description="Neumáticos para distintos vehículos" />
          <Category title="Repuestos" description="Repuestos y accesorios" />
        </div>
      </section>

      {/* PRODUCTOS DESTACADOS */}
      <section className="bg-[#e3ebf4] py-16">
        <div className="mx-auto max-w-7xl px-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-3xl font-bold text-gray-900">Productos destacados</h2>
              <p className="mt-2 text-gray-600">Algunos de nuestros productos.</p>
            </div>
            <Link href="/productos" className="text-sm font-semibold text-black hover:underline">
              Ver todos
            </Link>
          </div>

          <div className="mt-8 grid gap-6 md:grid-cols-4">
            {loading ? (
              <p className="text-gray-500">Cargando productos...</p>
            ) : errorProductos ? (
              <div role="status" className="rounded-xl border border-slate-200 bg-slate-50 p-6 text-slate-700 md:col-span-4">
                <p className="font-semibold">El catálogo se está preparando.</p>
                <p className="mt-1 text-sm">Los productos aparecerán cuando el servidor esté conectado.</p>
              </div>
            ) : productos.length === 0 ? (
              <p className="text-gray-500">No hay productos destacados disponibles.</p>
            ) : (
              productos.map((producto) => (
                <Product
                  key={producto.codigo}
                  name={producto.nombre}
                  code={producto.codigo}
                  price={producto.precio == null ? "Consultar precio" : `$${producto.precio.toLocaleString()}`}
                  image={producto.imagen}
                  stock={disponible(producto) ? 1 : 0}
                  loading={agregandoCodigo === producto.codigo}
                  onAgregar={handleAgregarAlCarrito}
                />
              ))
            )}
          </div>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="border-t-4 border-[#62c2df] bg-[var(--rapel-negro)] py-10 text-white">
        <div className="mx-auto max-w-7xl px-6">
          <h2 className="text-xl font-bold tracking-[0.2em]">R.A.P.E.L</h2>
          <p className="mt-2 text-sm text-[#8ad8ed]">Repuestos, accesorios y herramientas</p>
          <p className="mt-6 text-sm text-gray-500">Tandil, Buenos Aires, Argentina</p>
        </div>
      </footer>
    </main>
  );
}

// ==========================================
// COMPONENTE CATEGORÍA
// ==========================================
function Category({ title, description }) {
  const iconos = {
    Herramientas: "🔧",
    Lubricantes: "🛢️",
    Neumáticos: "🛞",
    Repuestos: "⚙️",
  };

  return (
    <Link href={"/productos?categoria=" + encodeURIComponent(title)} className="block rounded-xl border border-gray-200 bg-white p-6 text-left no-underline shadow-sm transition hover:-translate-y-1 hover:border-[#62c2df] hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#28499a]">
      <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-lg bg-[#e8f7fb] text-xl">
        {iconos[title] || "🔧"}
      </div>
      <h3 className="text-lg font-bold text-gray-900">{title}</h3>
      <p className="mt-2 text-sm text-gray-600">{description}</p>
      <span className="mt-4 inline-block text-sm font-semibold text-gray-800">Ver categoría →</span>
    </Link>
  );
}

// ==========================================
// COMPONENTE PRODUCTO
// ==========================================
function Product({ name, code, price, image, stock, loading, onAgregar }) {
  return (
    <div className="overflow-hidden rounded-xl border border-gray-200 bg-white shadow-sm">
      <div className="relative flex h-48 items-center justify-center bg-slate-50">
        <ImagenProducto src={image} alt={name} sizes="(max-width: 768px) 100vw, 25vw" />
      </div>
      <div className="p-5">
        <p className="text-xs text-gray-500">Código: {code}</p>
        <h3 className="mt-2 font-semibold text-gray-900">
          <Link href={"/productos/" + encodeURIComponent(code)} className="hover:underline">{name}</Link>
        </h3>
        <p className="mt-4 text-xl font-bold text-[#28499a]">{price}</p>
        <Link href={"/productos/" + encodeURIComponent(code)} className="mt-4 block w-full rounded-lg border-2 border-[#28499a] bg-white py-3 text-center text-sm font-semibold text-[#28499a] transition hover:bg-[#e8eefb]">
          Ver producto
        </Link>
        <button
          type="button"
          onClick={() => onAgregar({ codigo: code, nombre: name })}
          disabled={stock <= 0 || loading}
          className="mt-2 w-full rounded-lg bg-[#28499a] py-3 text-sm font-semibold text-white transition hover:bg-[#1b3474] disabled:cursor-not-allowed disabled:bg-gray-400"
        >
          {stock <= 0 ? (price === "Consultar precio" ? "Sólo consulta" : "Sin stock") : loading ? "Agregando..." : "Agregar al carrito"}
        </button>
      </div>
    </div>
  );
}
