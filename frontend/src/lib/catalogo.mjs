function normalizarTexto(valor) {
  return String(valor || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

export function filtrarProductos(
  productos,
  { busqueda = "", categoria = "", soloConStock = false, orden = "relevancia" } = {}
) {
  const termino = normalizarTexto(busqueda.trim());
  const resultado = (Array.isArray(productos) ? productos : []).filter((producto) => {
    const coincideBusqueda = !termino || [
      producto.nombre,
      producto.codigo,
      producto.sku,
      producto.marca,
      producto.categoria,
      producto.descripcion,
    ].some((valor) => normalizarTexto(valor).includes(termino));

    return (
      coincideBusqueda &&
      (!categoria || producto.categoria === categoria) &&
      (!soloConStock || Number(producto.stock) > 0)
    );
  });

  if (orden === "precio-asc") {
    resultado.sort((a, b) => Number(a.precio || 0) - Number(b.precio || 0));
  } else if (orden === "precio-desc") {
    resultado.sort((a, b) => Number(b.precio || 0) - Number(a.precio || 0));
  } else if (orden === "nombre") {
    resultado.sort((a, b) =>
      String(a.nombre || "").localeCompare(String(b.nombre || ""), "es")
    );
  }

  return resultado;
}
