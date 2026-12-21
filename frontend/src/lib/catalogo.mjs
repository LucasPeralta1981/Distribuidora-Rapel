export function normalizarTexto(valor) {
  return String(valor || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

// Muchos artículos de Impotools llegan sin marca. Los códigos EMTOP empiezan
// con "E" + letra (EMYH1350, EHGT979K, EPBXS101...). Sólo se usa para mostrar.
export function marcaVisible(producto) {
  const marca = String(producto?.marca || "").trim();
  if (marca && marca.toLowerCase() !== "string") return marca;
  const proveedor = String(producto?.proveedor || "").toLowerCase();
  const codigo = String(producto?.codigo || "");
  if (proveedor === "impotools" && /^E[A-Z]/.test(codigo)) return "EMTOP";
  return "";
}

// Código visible del artículo: SKU si existe, si no el código interno.
export function codigoVisible(producto) {
  return String(producto?.sku || producto?.codigo || "").trim();
}

// Disponible = tiene stock o se vende a pedido (y no es sólo de consulta).
export function estaDisponible(producto) {
  if (producto?.venta_habilitada === false || producto?.solo_consulta) return false;
  return Number(producto?.stock) > 0 || Boolean(producto?.a_pedido);
}

export function filtrarProductos(
  productos,
  { busqueda = "", categoria = "", marca = "", soloConStock = false, orden = "relevancia" } = {}
) {
  const termino = normalizarTexto(busqueda.trim());
  const resultado = (Array.isArray(productos) ? productos : []).filter((producto) => {
    const coincideBusqueda = !termino || [
      producto.nombre,
      producto.codigo,
      producto.sku,
      producto.marca,
      marcaVisible(producto),
      producto.categoria,
      producto.descripcion,
    ].some((valor) => normalizarTexto(valor).includes(termino));

    return (
      coincideBusqueda &&
      (!categoria || producto.categoria === categoria) &&
      (!marca || normalizarTexto(marcaVisible(producto)) === normalizarTexto(marca)) &&
      (!soloConStock || estaDisponible(producto))
    );
  });

  if (orden === "precio-asc") {
    resultado.sort((a, b) => Number(a.precio ?? Infinity) - Number(b.precio ?? Infinity));
  } else if (orden === "precio-desc") {
    resultado.sort((a, b) => Number(b.precio ?? -1) - Number(a.precio ?? -1));
  } else if (orden === "nombre") {
    resultado.sort((a, b) =>
      String(a.nombre || "").localeCompare(String(b.nombre || ""), "es")
    );
  }

  return resultado;
}
