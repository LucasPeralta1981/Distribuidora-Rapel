"use client";
import { Suspense, useState, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { API_URL, authFetch } from "../../../lib/api";
import { BuscadorProducto, BuscadorProveedor, buscarProductosAdmin } from "../../../components/BuscadoresAdmin";
import { normalizar } from "../../../lib/autocompletar.mjs";

const CATEGORIAS_CARGA = ["Herramientas", "Lubricantes", "Neumáticos", "Repuestos", "Revestimientos", "Calzado de seguridad"];

export default function CargarProductoPage() {
  return <Suspense fallback={<div className="p-6 text-sm text-slate-600">Preparando la carga del producto…</div>}><CargarProductoContenido /></Suspense>;
}

function CargarProductoContenido() {
  const searchParams = useSearchParams();
  const proveedorInicial = searchParams.get("proveedor")?.trim() || "";
  const sitioProveedor = (() => {
    try {
      const url = new URL(searchParams.get("sitio") || "");
      return url.protocol === "https:" || url.protocol === "http:" ? url.href : "";
    } catch {
      return "";
    }
  })();
  const [producto, setProducto] = useState(() => ({
    nombre: "",
    codigo: "",
    sku: "",
    precio: "",
    precio_mayorista: "",
    stock: "",
    categoria: "Herramientas",
    proveedor: proveedorInicial,
    descripcion: "",
    venta_habilitada: true
  }));
  const [mensaje, setMensaje] = useState("");
  const [codigoRepetido, setCodigoRepetido] = useState(null);
  const [loading, setLoading] = useState(false);
  const [modoMasivo, setModoMasivo] = useState(false);
  const router = useRouter();

  // Verificar si es admin
  useEffect(() => {
    const tipo = localStorage.getItem("userRole") || localStorage.getItem("userTipo");
    if (!tipo || tipo.toUpperCase() !== "ADMIN") {
      router.replace("/login");
    }

  }, [router]);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setProducto(prev => ({
      ...prev,
      [name]: value
    }));
  };

  // Copia los datos de un artículo existente (sin código, SKU ni stock) para cargar uno parecido.
  const copiarDe = (origen) => {
    setProducto((prev) => ({
      ...prev,
      nombre: origen.nombre || prev.nombre,
      precio: origen.precio != null ? String(origen.precio) : prev.precio,
      precio_mayorista: origen.precio_mayorista != null ? String(origen.precio_mayorista) : "",
      categoria: CATEGORIAS_CARGA.includes(origen.categoria) ? origen.categoria : prev.categoria,
      proveedor: origen.proveedor || prev.proveedor,
      descripcion: origen.descripcion || prev.descripcion,
      venta_habilitada: origen.venta_habilitada !== false,
    }));
    setMensaje(`Datos copiados de ${origen.codigo}. Completá el código, el SKU y el stock del nuevo producto.`);
  };

  // Avisa si el código ya existe en el catálogo (al salir del campo).
  const revisarCodigo = async () => {
    const codigo = producto.codigo.trim();
    if (codigo.length < 2) {
      setCodigoRepetido(null);
      return;
    }
    try {
      const encontrados = await buscarProductosAdmin(codigo, undefined, { limite: 5, estado: "todos" });
      setCodigoRepetido(encontrados.find((p) => normalizar(p.codigo) === normalizar(codigo)) || null);
    } catch {
      setCodigoRepetido(null);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMensaje("");
    setLoading(true);

    // Validaciones básicas
    const precio = Number(producto.precio);
    const precioMayorista = producto.precio_mayorista === "" ? null : Number(producto.precio_mayorista);
    const stock = Number(producto.stock);
    if (
      !producto.nombre.trim() ||
      !producto.codigo.trim() ||
      producto.precio === "" ||
      producto.stock === "" ||
      !Number.isFinite(precio) ||
      precio < 0 ||
      (precioMayorista !== null && (!Number.isFinite(precioMayorista) || precioMayorista < 0)) ||
      !Number.isInteger(stock) ||
      stock < 0
    ) {
      setMensaje("❌ Completá todos los campos obligatorios.");
      setLoading(false);
      return;
    }

    // Preparar el payload según lo que espera tu backend
    // Asumimos que tu endpoint POST /productos/ espera un objeto Producto
    const payload = {
      nombre: producto.nombre,
      codigo: producto.codigo,
      sku: producto.sku.trim() || producto.codigo.trim().toUpperCase(),
      precio,
      precio_mayorista: precioMayorista,
      stock,
      categoria: producto.categoria,
      proveedor: producto.proveedor.trim(),
      descripcion: producto.descripcion || "",
      venta_habilitada: producto.venta_habilitada !== false
    };

    try {
      const res = await authFetch(`${API_URL}/productos/`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(payload)
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || "Error al cargar el producto");
      }

      setMensaje("✅ ¡Producto cargado con éxito!");
      
      // Limpiar formulario
      setProducto({
        nombre: "",
        codigo: "",
        sku: "",
        precio: "",
        precio_mayorista: "",
        stock: "",
        categoria: "Herramientas",
        proveedor: proveedorInicial,
        descripcion: ""
      });

      // Opcional: recargar la lista si tenés una
      // router.push("/admin/pedidos"); // O redirigir a otra página

    } catch (err) {
      console.error("Error:", err);
      setMensaje(`❌ ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#f5f7fa] p-4 sm:p-6">
      <div className="mx-auto max-w-5xl rounded-lg bg-white p-6 shadow-md sm:p-8">
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <h1 className="text-3xl font-bold text-gray-900">{modoMasivo ? "Importar productos" : "Cargar nuevo producto"}</h1>
          <button
            type="button"
            onClick={() => { setModoMasivo((actual) => !actual); setMensaje(""); }}
            className="min-h-11 rounded-lg border border-[#243f8c] px-4 py-2 font-semibold text-[#243f8c] transition hover:bg-blue-50"
          >
            {modoMasivo ? "Volver a carga individual" : "Importar desde una planilla"}
          </button>
        </div>

        {modoMasivo ? <ImportadorMasivo /> : <>
        
        {mensaje && (
          <div className={`mb-6 p-4 rounded-lg ${mensaje.includes("✅") ? "bg-green-50 border border-green-200" : "bg-red-50 border border-red-200"}`}>
            <p className={`font-medium ${mensaje.includes("✅") ? "text-green-700" : "text-red-700"}`}>
              {mensaje}
            </p>
          </div>
        )}

        {proveedorInicial && (
          <aside className="mb-5 rounded-lg border border-sky-200 bg-sky-50 p-4">
            <p className="font-semibold text-sky-950">Carga vinculada a {proveedorInicial}</p>
            <p className="mt-1 text-sm text-sky-900">Consultá el catálogo del proveedor y completá los datos del producto acá. Revisá precio, stock e imágenes antes de guardar.</p>
            {sitioProveedor && <a href={sitioProveedor} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex font-semibold text-[#243f8c] underline">Abrir sitio del proveedor en otra pestaña</a>}
          </aside>
        )}

        <div className="mb-5 rounded-lg border border-slate-200 bg-slate-50 p-4">
          <label htmlFor="copiar-producto" className="block text-sm font-medium text-gray-700">Copiar datos de un producto existente (opcional)</label>
          <div className="mt-1">
            <BuscadorProducto id="copiar-producto" estado="todos" alElegir={copiarDe} className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2" />
          </div>
          <p className="mt-1 text-xs text-gray-500">Trae nombre, precios, categoría, proveedor y descripción. El código, el SKU y el stock quedan para completar.</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="producto-nombre" className="block text-sm font-medium text-gray-700 mb-1">
                Nombre del Producto <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                id="producto-nombre"
                name="nombre"
                value={producto.nombre}
                onChange={handleChange}
                required
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
                placeholder="Ej.: Amoladora Bosch GWS700"
              />
            </div>

            <div>
              <label htmlFor="producto-codigo" className="block text-sm font-medium text-gray-700 mb-1">
                Código <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                id="producto-codigo"
                name="codigo"
                value={producto.codigo}
                onChange={(e) => { handleChange(e); setCodigoRepetido(null); }}
                onBlur={revisarCodigo}
                required
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
                placeholder="Ej.: AMO001"
              />
              {codigoRepetido && (
                <p role="alert" className="mt-1 text-xs text-amber-800">
                  Ya existe: {codigoRepetido.nombre} ({codigoRepetido.codigo}). Usá otro código: el sistema no permite repetirlo.
                </p>
              )}
            </div>
          </div>

          <div>
            <label htmlFor="producto-sku" className="block text-sm font-medium text-gray-700 mb-1">
              SKU (opcional; se usa el código si queda vacío)
            </label>
            <input
              id="producto-sku"
              type="text"
              name="sku"
              value={producto.sku}
              onChange={handleChange}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="Ej.: BOS-GWS700"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label htmlFor="producto-precio" className="block text-sm font-medium text-gray-700 mb-1">
                Precio ($) <span className="text-red-500">*</span>
              </label>
              <input
                type="number"
                id="producto-precio"
                name="precio"
                value={producto.precio}
                onChange={handleChange}
                required
                min="0"
                step="0.01"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
                placeholder="Ej.: 159999"
              />
            </div>

            <div>
              <label htmlFor="producto-precio-mayorista" className="block text-sm font-medium text-gray-700 mb-1">Precio mayorista B2B (opcional)</label>
              <input type="number" id="producto-precio-mayorista" name="precio_mayorista" value={producto.precio_mayorista} onChange={handleChange} min="0" step="0.01" className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent" placeholder="Vacío: usa el precio minorista" />
            </div>

            <div>
              <label htmlFor="producto-stock" className="block text-sm font-medium text-gray-700 mb-1">
                Stock <span className="text-red-500">*</span>
              </label>
              <input
                type="number"
                id="producto-stock"
                name="stock"
                value={producto.stock}
                onChange={handleChange}
                required
                min="0"
                step="1"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
                placeholder="Ej.: 10"
              />
            </div>
          </div>

          <label className="flex items-start gap-3 rounded-lg border border-gray-200 p-3 text-sm text-gray-700">
            <input
              type="checkbox"
              checked={producto.venta_habilitada !== false}
              onChange={(e) => setProducto(prev => ({ ...prev, venta_habilitada: e.target.checked }))}
              className="mt-1"
            />
            <span><strong>Venta habilitada.</strong> Si lo destildás, el producto queda solo para consulta: el público ve fotos y datos, sin precio ni carrito, con el botón de WhatsApp.</span>
          </label>

          <div>
            <label htmlFor="producto-categoria" className="block text-sm font-medium text-gray-700 mb-1">
              Categoría
            </label>
            <select
              name="categoria"
              id="producto-categoria"
              value={producto.categoria}
              onChange={handleChange}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
            >
              <option value="Herramientas">Herramientas</option>
              <option value="Lubricantes">Lubricantes</option>
              <option value="Neumáticos">Neumáticos</option>
              <option value="Repuestos">Repuestos</option>
              <option value="Revestimientos">Revestimientos</option>
              <option value="Calzado de seguridad">Calzado de seguridad</option>
            </select>
          </div>

          <div>
            <label htmlFor="producto-proveedor" className="block text-sm font-medium text-gray-700 mb-1">
              Proveedor (opcional)
            </label>
            <BuscadorProveedor
              id="producto-proveedor"
              valor={producto.proveedor}
              alCambiar={(v) => setProducto((prev) => ({ ...prev, proveedor: v }))}
              inputProps={{ name: "proveedor" }}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="Nombre del proveedor (ej.: Impotools)"
            />
          </div>

          <div>
            <label htmlFor="producto-descripcion" className="block text-sm font-medium text-gray-700 mb-1">
              Descripción (Opcional)
            </label>
            <textarea
              name="descripcion"
              id="producto-descripcion"
              value={producto.descripcion}
              onChange={handleChange}
              rows="3"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="Detalles adicionales del producto..."
            />
          </div>

          <div className="flex gap-4 pt-4">
            <button
              type="submit"
              disabled={loading}
              className={`flex-1 py-3 px-4 rounded-lg font-semibold text-white transition ${
                loading
                  ? "bg-gray-400 cursor-not-allowed"
                  : "bg-[#243f8c] hover:bg-[#1f3a7d]"
              }`}
            >
              {loading ? "Cargando…" : "Guardar producto"}
            </button>
            
            <button
              type="button"
              onClick={() => router.push("/admin/pedidos")}
              className="px-4 py-3 rounded-lg border border-gray-300 bg-white text-gray-700 hover:bg-gray-50 font-semibold"
            >
              Volver
            </button>
          </div>
        </form>
        </>}
      </div>
    </div>
  );
}

function ImportadorMasivo() {
  const [archivo, setArchivo] = useState(null);
  const [vistaPrevia, setVistaPrevia] = useState(null);
  const [mensaje, setMensaje] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [claveArchivo, setClaveArchivo] = useState(0);
  const errores = vistaPrevia?.errores || [];
  const productos = vistaPrevia?.productos || [];

  const seleccionarArchivo = (evento) => {
    const seleccionado = evento.target.files?.[0] || null;
    setVistaPrevia(null);
    setMensaje(null);
    if (!seleccionado) {
      setArchivo(null);
      return;
    }
    const extension = seleccionado.name.split(".").pop()?.toLowerCase();
    if (!["csv", "xlsx"].includes(extension)) {
      setArchivo(null);
      setMensaje({ tipo: "error", texto: "Elegí un archivo CSV o Excel .xlsx." });
      return;
    }
    if (seleccionado.size > 4 * 1024 * 1024) {
      setArchivo(null);
      setMensaje({ tipo: "error", texto: "El archivo no puede superar los 4 MB." });
      return;
    }
    setArchivo(seleccionado);
  };

  const enviarArchivo = async (accion) => {
    if (!archivo) return;
    setCargando(true);
    setMensaje(null);
    try {
      const formulario = new FormData();
      formulario.append("archivo", archivo);
      const respuesta = await authFetch(`${API_URL}/excel/${accion}`, {
        method: "POST",
        body: formulario,
      });
      const datos = await respuesta.json();
      if (!respuesta.ok) {
        const detalle = datos?.detail;
        if (detalle && typeof detalle === "object" && Array.isArray(detalle.errores)) {
          setVistaPrevia((actual) => ({ ...(actual || { total_filas: 0, productos: [] }), errores: detalle.errores }));
        }
        const texto = typeof detalle === "string" ? detalle : detalle?.mensaje;
        throw new Error(texto || "No se pudo procesar el archivo.");
      }

      if (accion === "previsualizar") {
        setVistaPrevia(datos);
        setMensaje(datos.errores?.length
          ? { tipo: "error", texto: "Revisá las observaciones antes de importar." }
          : { tipo: "exito", texto: `${datos.total_filas} productos listos para importar.` });
      } else {
        setArchivo(null);
        setVistaPrevia(null);
        setClaveArchivo((actual) => actual + 1);
        setMensaje({ tipo: "exito", texto: `Se importaron ${datos.productos_importados} productos correctamente.` });
      }
    } catch (error) {
      setMensaje({ tipo: "error", texto: error.message || "No se pudo conectar con el servidor." });
    } finally {
      setCargando(false);
    }
  };

  const descargarPlantilla = () => {
    const csv = [
      "codigo,sku,nombre,marca,proveedor,categoria,descripcion,precio,precio_mayorista,stock,imagen",
    ].join("\r\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
    const enlace = document.createElement("a");
    enlace.href = url;
    enlace.download = "plantilla-productos-rapel.csv";
    enlace.click();
    URL.revokeObjectURL(url);
  };

  const puedeImportar = Boolean(archivo && vistaPrevia && productos.length > 0 && errores.length === 0);

  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="text-lg font-bold text-slate-900">Prepará tu planilla</h2>
        <p className="mt-2 text-sm text-slate-600">Usá CSV o Excel .xlsx, con hasta 2.000 productos y 4 MB. Completá código, nombre, categoría, precio minorista y stock. El precio mayorista por artículo es opcional; si queda vacío, se usa el minorista. También podés agregar proveedor. Si el SKU queda vacío, se usará el código.</p>
        <p className="mt-2 text-sm text-slate-600">Los productos repetidos se marcarán para evitar duplicados. Esta carga agrega productos nuevos; no modifica los que ya están en el catálogo.</p>
        <button type="button" onClick={descargarPlantilla} className="mt-4 min-h-10 rounded-lg border border-[#243f8c] px-4 py-2 text-sm font-semibold text-[#243f8c] transition hover:bg-blue-50">
          Descargar plantilla CSV
        </button>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <label htmlFor="productos-planilla" className="block text-sm font-semibold text-slate-800">Archivo de productos</label>
        <input
          key={claveArchivo}
          id="productos-planilla"
          type="file"
          accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={seleccionarArchivo}
          className="mt-2 block w-full rounded-lg border border-slate-300 p-3 text-sm text-slate-700 file:mr-4 file:rounded-md file:border-0 file:bg-[#e8f7fb] file:px-4 file:py-2 file:font-semibold file:text-[#173274]"
        />
        {archivo && <p className="mt-2 text-sm text-slate-600">Seleccionado: <span className="font-medium text-slate-900">{archivo.name}</span></p>}

        {mensaje && <p role={mensaje.tipo === "error" ? "alert" : "status"} className={`mt-4 rounded-lg border p-3 text-sm ${mensaje.tipo === "error" ? "border-red-200 bg-red-50 text-red-800" : "border-green-200 bg-green-50 text-green-800"}`}>{mensaje.texto}</p>}

        <div className="mt-4 flex flex-col gap-3 sm:flex-row">
          <button type="button" onClick={() => enviarArchivo("previsualizar")} disabled={!archivo || cargando} className="min-h-11 rounded-lg bg-[#243f8c] px-5 py-2 font-semibold text-white transition hover:bg-[#1b3474] disabled:cursor-not-allowed disabled:bg-slate-300">
            {cargando ? "Procesando…" : "Revisar archivo"}
          </button>
          <button type="button" onClick={() => enviarArchivo("importar")} disabled={!puedeImportar || cargando} className="min-h-11 rounded-lg bg-[#62c2df] px-5 py-2 font-semibold text-[#07101d] transition hover:bg-[#8ad8ed] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500">
            Confirmar e importar{productos.length ? ` (${productos.length})` : ""}
          </button>
        </div>
      </section>

      {vistaPrevia && <>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-slate-200 p-4"><strong className="block text-2xl text-[#243f8c]">{vistaPrevia.total_filas}</strong><span className="text-sm text-slate-600">Filas leídas</span></div>
          <div className="rounded-lg border border-green-200 p-4"><strong className="block text-2xl text-green-700">{productos.length}</strong><span className="text-sm text-slate-600">Listos para importar</span></div>
          <div className={`rounded-lg border p-4 ${errores.length ? "border-red-200" : "border-green-200"}`}><strong className={`block text-2xl ${errores.length ? "text-red-700" : "text-green-700"}`}>{errores.length}</strong><span className="text-sm text-slate-600">Observaciones</span></div>
        </div>

        {errores.length > 0 && <section className="overflow-hidden rounded-xl border border-red-200 bg-white">
          <div className="border-b border-red-100 bg-red-50 px-4 py-3"><h2 className="font-bold text-red-900">Corregí estas filas y volvé a revisar</h2><p className="mt-1 text-sm text-red-800">No se guardará ningún producto mientras haya observaciones.</p></div>
          <ul className="divide-y divide-slate-100">
            {errores.map((error, indice) => <li key={`${error.fila ?? "archivo"}-${indice}`} className="px-4 py-3 text-sm text-slate-700"><strong>{error.fila ? `Fila ${error.fila}` : "Archivo"}:</strong> {error.mensaje}</li>)}
          </ul>
        </section>}

        {productos.length > 0 && <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-3"><h2 className="font-bold text-slate-900">Vista previa</h2><p className="mt-1 text-sm text-slate-600">Se muestran hasta 8 productos.</p></div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-600"><tr><th className="px-3 py-3">Fila</th><th className="px-3 py-3">Código</th><th className="px-3 py-3">Producto</th><th className="px-3 py-3">Proveedor</th><th className="px-3 py-3">Categoría</th><th className="px-3 py-3">Precio minorista</th><th className="px-3 py-3">Precio B2B</th><th className="px-3 py-3">Stock</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {productos.slice(0, 8).map(({ fila, producto }) => <tr key={`${fila}-${producto.codigo}`}><td className="whitespace-nowrap px-3 py-3 text-slate-500">{fila}</td><td className="whitespace-nowrap px-3 py-3 font-medium text-slate-900">{producto.codigo}</td><td className="min-w-40 px-3 py-3 text-slate-800">{producto.nombre}</td><td className="whitespace-nowrap px-3 py-3 text-slate-700">{producto.proveedor || "—"}</td><td className="whitespace-nowrap px-3 py-3 text-slate-700">{producto.categoria}</td><td className="whitespace-nowrap px-3 py-3 text-slate-700">{Number(producto.precio).toLocaleString("es-AR", { style: "currency", currency: "ARS" })}</td><td className="whitespace-nowrap px-3 py-3 text-slate-700">{producto.precio_mayorista == null ? "Igual al minorista" : Number(producto.precio_mayorista).toLocaleString("es-AR", { style: "currency", currency: "ARS" })}</td><td className="whitespace-nowrap px-3 py-3 text-slate-700">{producto.stock}</td></tr>)}
              </tbody>
            </table>
          </div>
        </section>}
      </>}
    </div>
  );
}
