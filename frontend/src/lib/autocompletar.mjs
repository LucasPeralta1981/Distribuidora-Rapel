// Utilidades puras de los buscadores con sugerencias (se prueban con `npm test`).
// El componente visual está en components/Autocompletar.js.

export const ESPERA_MS = 250;
export const MINIMO_CARACTERES = 2;
export const MAXIMO_SUGERENCIAS = 10;

export function normalizar(valor) {
  return String(valor ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

export function terminoValido(texto, minimo = MINIMO_CARACTERES) {
  return String(texto ?? "").trim().length >= minimo;
}

// ↑ / ↓ dan la vuelta; -1 = nada resaltado.
export function siguienteIndice(actual, paso, total) {
  if (!total) return -1;
  if (actual < 0) return paso > 0 ? 0 : total - 1;
  return (actual + paso + total) % total;
}

function limite(valor, porDefecto = MAXIMO_SUGERENCIAS, tope = 20) {
  return Math.min(tope, Math.max(1, Number(valor) || porDefecto));
}

// ---------------------------------------------------------------------------
// Rutas
// ---------------------------------------------------------------------------

// Endpoint liviano del panel (backend nuevo).
export function rutaSugerenciasAdmin(texto, { limite: max = MAXIMO_SUGERENCIAS, estado = "activos" } = {}) {
  if (!terminoValido(texto)) return null;
  const q = new URLSearchParams({ q: String(texto).trim(), limite: String(limite(max)), estado });
  return `/productos/admin/sugerencias?${q.toString()}`;
}

// Respaldo que ya está publicado: GET /productos/admin/listado.
export function rutaListadoAdminSugerencias(texto, { limite: max = MAXIMO_SUGERENCIAS, estado = "activos" } = {}) {
  if (!terminoValido(texto)) return null;
  const q = new URLSearchParams({
    buscar: String(texto).trim(),
    estado,
    orden: "nombre",
    pagina: "1",
    limite: String(limite(max)),
    facetas: "false",
  });
  return `/productos/admin/listado?${q.toString()}`;
}

// Tienda: GET /productos/listado (público).
export function rutaSugerenciasTienda(texto, max = 6) {
  if (!terminoValido(texto)) return null;
  const q = new URLSearchParams({
    buscar: String(texto).trim(),
    pagina: "1",
    limite: String(limite(max, 6)),
    orden: "relevancia",
    facetas: "false",
  });
  return `/productos/listado?${q.toString()}`;
}

export function itemsDeRespuesta(datos) {
  if (Array.isArray(datos)) return datos;
  return Array.isArray(datos?.items) ? datos.items : [];
}

// ---------------------------------------------------------------------------
// Orden: código/SKU exacto primero (misma regla que el backend)
// ---------------------------------------------------------------------------

export function puntajeProducto(producto, texto) {
  const termino = normalizar(texto);
  if (!termino) return 9;
  const codigos = [normalizar(producto?.codigo), normalizar(producto?.sku)].filter(Boolean);
  if (codigos.includes(termino)) return 0;
  if (codigos.some((c) => c.startsWith(termino))) return 1;
  const nombre = normalizar(producto?.nombre);
  if (nombre.startsWith(termino)) return 2;
  const primera = termino.split(/\s+/)[0];
  if (nombre.split(/\s+/).some((p) => p.startsWith(primera))) return 3;
  if (normalizar(producto?.marca).startsWith(primera) || normalizar(producto?.modelo).startsWith(primera)) return 4;
  return 5;
}

export function ordenarProductos(lista, texto, max = MAXIMO_SUGERENCIAS) {
  return (Array.isArray(lista) ? lista : [])
    .map((p, i) => ({ p, i, s: puntajeProducto(p, texto) }))
    .sort((a, b) => a.s - b.s || a.i - b.i)
    .slice(0, max)
    .map((x) => x.p);
}

// ---------------------------------------------------------------------------
// Productos: qué se muestra y qué se carga al elegir
// ---------------------------------------------------------------------------

export function codigoVisible(producto) {
  return String(producto?.sku || producto?.codigo || "").trim();
}

export function esSoloConsulta(producto) {
  return producto?.venta_habilitada === false || Boolean(producto?.solo_consulta);
}

// Precio que corresponde mostrar en la tienda: los de solo consulta (aceites,
// neumáticos…) o sin precio se muestran como "Consultar".
export function precioTienda(producto) {
  if (esSoloConsulta(producto)) return { tipo: "consulta", texto: "Consultar precio" };
  const precio = Number(producto?.precio);
  if (producto?.precio == null || producto?.precio === "" || !Number.isFinite(precio)) {
    return { tipo: "consulta", texto: "Consultar precio" };
  }
  return { tipo: "precio", valor: precio, mayorista: producto?.precio_tipo === "MAYORISTA" };
}

// Etiqueta corta de disponibilidad para la lista de sugerencias.
export function disponibilidadCorta(producto) {
  if (esSoloConsulta(producto)) return { tipo: "consulta", texto: "Consultar" };
  const stock = Number(producto?.stock);
  if (stock > 0) return { tipo: "stock", texto: `Stock ${stock}` };
  if (producto?.a_pedido) return { tipo: "pedido", texto: "A pedido" };
  return { tipo: "sin", texto: "Sin stock" };
}

// Ítem de una nota de pedido / presupuesto a partir del producto elegido.
export function itemDesdeProducto(producto, cantidad = 1) {
  const precio = Number(producto?.precio);
  return {
    codigo: codigoVisible(producto),
    codigo_interno: String(producto?.codigo || ""),
    nombre: String(producto?.nombre || ""),
    marca: String(producto?.marca || ""),
    cantidad,
    precio: Number.isFinite(precio) && !esSoloConsulta(producto) ? precio : 0,
  };
}

// ---------------------------------------------------------------------------
// Clientes y proveedores (listas chicas: se filtran en el navegador)
// ---------------------------------------------------------------------------

const CAMPOS_CLIENTE = ["nombre", "empresa", "email", "cuit", "telefono", "localidad"];

export function filtrarClientes(lista, texto, max = MAXIMO_SUGERENCIAS) {
  const palabras = normalizar(texto).split(/\s+/).filter(Boolean);
  if (!palabras.length) return [];
  const digitos = String(texto || "").replace(/\D/g, "");
  const resultado = [];
  for (const cliente of Array.isArray(lista) ? lista : []) {
    if (!cliente || String(cliente.rol || "").toUpperCase() === "ADMIN") continue;
    const pajar = CAMPOS_CLIENTE.map((c) => normalizar(cliente[c])).join(" ");
    const cuit = String(cliente.cuit || "").replace(/\D/g, "");
    const coincide = palabras.every((p) => pajar.includes(p)) || (digitos.length >= 3 && cuit.includes(digitos));
    if (!coincide) continue;
    const empieza = normalizar(cliente.nombre).startsWith(palabras[0]) || normalizar(cliente.email).startsWith(palabras[0]);
    resultado.push({ cliente, s: empieza ? 0 : 1 });
  }
  return resultado
    .sort((a, b) => a.s - b.s || normalizar(a.cliente.nombre).localeCompare(normalizar(b.cliente.nombre)))
    .slice(0, max)
    .map((x) => x.cliente);
}

export function direccionCompleta(datos) {
  return [datos?.direccion, datos?.localidad, datos?.provincia]
    .map((v) => String(v || "").trim())
    .filter((v) => v && v.toLowerCase() !== "string")
    .join(", ");
}

// Datos de un cliente para un formulario (presupuesto, nota de pedido).
export function datosClienteFormulario(cliente) {
  const empresa = String(cliente?.empresa || "").trim();
  return {
    nombre: empresa || String(cliente?.nombre || "").trim(),
    cuit: String(cliente?.cuit || "").trim(),
    telefono: String(cliente?.telefono || "").trim(),
    email: String(cliente?.email || "").trim(),
    direccion: direccionCompleta(cliente),
  };
}

export function filtrarNombres(lista, texto, max = MAXIMO_SUGERENCIAS) {
  const t = normalizar(texto);
  if (!t) return [];
  const vistos = new Set();
  const salida = [];
  for (const valor of Array.isArray(lista) ? lista : []) {
    const nombre = String(valor || "").trim();
    const clave = normalizar(nombre);
    if (!nombre || vistos.has(clave) || !clave.includes(t)) continue;
    vistos.add(clave);
    salida.push({ nombre, s: clave.startsWith(t) ? 0 : 1 });
  }
  return salida.sort((a, b) => a.s - b.s || a.nombre.localeCompare(b.nombre)).slice(0, max).map((x) => x.nombre);
}

// ---------------------------------------------------------------------------
// Checkout: lo que ya se sabe del cliente logueado
// ---------------------------------------------------------------------------

function limpio(valor) {
  const texto = String(valor ?? "").trim();
  return texto.toLowerCase() === "string" ? "" : texto;
}

export function datosCheckoutDesdePerfil(perfil) {
  const p = perfil && typeof perfil === "object" ? perfil : {};
  return {
    nombre: limpio(p.nombre),
    empresa: limpio(p.empresa),
    email: limpio(p.email),
    telefono: limpio(p.telefono),
    cuit: limpio(p.cuit),
    calle: limpio(p.direccion),
    localidad: limpio(p.localidad),
    provincia: limpio(p.provincia),
    codigo_postal: limpio(p.codigo_postal || p.cp),
  };
}

// La API guarda la dirección de envío como un solo texto (máx. 300).
export function armarDireccionEnvio({ calle = "", localidad = "", provincia = "", codigo_postal = "" } = {}) {
  const partes = [calle, localidad, provincia].map((v) => String(v || "").trim()).filter(Boolean);
  const cp = String(codigo_postal || "").trim();
  if (cp) partes.push(`CP ${cp}`);
  return partes.join(", ").slice(0, 300);
}
