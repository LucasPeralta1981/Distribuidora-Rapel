import assert from "node:assert/strict";
import test from "node:test";
import {
  ESTADO_VACIO,
  agregarPagina,
  estadoDesdeUrl,
  hayFiltrosActivos,
  listadoLocal,
  normalizarListado,
  rutaListado,
  rutaListadoAdmin,
  rutaSugerencias,
  urlTienda,
  valoresFaceta,
} from "./paginacion.mjs";

test("los filtros de la URL ida y vuelta (enlace para compartir)", () => {
  const estado = estadoDesdeUrl(new URLSearchParams("categoria=Neumáticos&marca=Dunlop&buscar=175%2F70&orden=precio-asc&disponible=1&precio_min=1000"));
  assert.equal(estado.categoria, "Neumáticos");
  assert.equal(estado.marca, "Dunlop");
  assert.equal(estado.buscar, "175/70");
  assert.equal(estado.orden, "precio-asc");
  assert.equal(estado.disponible, true);
  assert.equal(estado.precio_min, "1000");
  assert.deepEqual(estadoDesdeUrl(new URLSearchParams(urlTienda(estado).split("?")[1])), estado);
  assert.equal(urlTienda(ESTADO_VACIO), "/productos");
  assert.equal(hayFiltrosActivos(ESTADO_VACIO), false);
});

test("descarta valores inválidos de la URL", () => {
  const estado = estadoDesdeUrl({ orden: "<script>", precio_min: "-5", precio_max: "abc", disponible: "no" });
  assert.equal(estado.orden, "relevancia");
  assert.equal(estado.precio_min, "");
  assert.equal(estado.precio_max, "");
  assert.equal(estado.disponible, false);
});

test("arma la consulta paginada al backend con límite acotado", () => {
  const ruta = rutaListado({ ...ESTADO_VACIO, categoria: "Herramientas", disponible: true }, { pagina: 3, limite: 500, facetas: false });
  const [camino, query] = ruta.split("?");
  const parametros = new URLSearchParams(query);
  assert.equal(camino, "/productos/listado");
  assert.equal(parametros.get("categoria"), "Herramientas");
  assert.equal(parametros.get("pagina"), "3");
  assert.equal(parametros.get("limite"), "100");
  assert.equal(parametros.get("facetas"), "false");
  assert.equal(parametros.get("disponible"), "1");
  assert.equal(parametros.get("orden"), null);
});

test("el scroll infinito no repite artículos", () => {
  const juntos = agregarPagina([{ codigo: "A" }, { codigo: "B" }], [{ codigo: "B" }, { codigo: "C" }]);
  assert.deepEqual(juntos.map((p) => p.codigo), ["A", "B", "C"]);
});

test("respaldo local: pagina y cuenta igual que el servidor", () => {
  const productos = [
    { codigo: "E1", nombre: "Amoladora", categoria: "Herramientas", marca: "EMTOP", stock: 2, precio: 10 },
    { codigo: "E2", nombre: "Batería", categoria: "Herramientas", marca: "EMTOP", stock: 0, precio: 20 },
    { codigo: "T1", nombre: "Taladro", categoria: "Herramientas", marca: "TOTAL", stock: 1, precio: 30 },
    { codigo: "L1", nombre: "Aceite", categoria: "Lubricantes", marca: "Shell", stock: 1, venta_habilitada: false },
    { codigo: "X", nombre: "Basura", categoria: "string" },
  ];
  const r = listadoLocal(productos, { ...ESTADO_VACIO, categoria: "Herramientas" }, { pagina: 1, limite: 2 });
  assert.equal(r.total, 3);
  assert.equal(r.items.length, 2);
  assert.equal(r.hay_mas, true);
  assert.deepEqual(r.facetas.categorias, [{ valor: "Herramientas", cantidad: 3 }, { valor: "Lubricantes", cantidad: 1 }]);
  assert.deepEqual(r.facetas.marcas.map((m) => m.valor), ["EMTOP", "TOTAL"]);
  const busqueda = listadoLocal(productos, { ...ESTADO_VACIO, buscar: "bateria" });
  assert.deepEqual(busqueda.items.map((p) => p.codigo), ["E2"]);
  const normal = normalizarListado(r);
  assert.equal(normal.hayMas, true);
  assert.equal(normalizarListado(null).items.length, 0);
});

test("rutas del panel y sugerencias", () => {
  const ruta = rutaListadoAdmin({ buscar: " bomba ", estado: "todos", proveedor: "Icepar", sin_sku: true }, { pagina: 2 });
  const parametros = new URLSearchParams(ruta.split("?")[1]);
  assert.equal(parametros.get("buscar"), "bomba");
  assert.equal(parametros.get("estado"), "todos");
  assert.equal(parametros.get("sin_sku"), "true");
  assert.equal(parametros.get("pagina"), "2");
  assert.equal(parametros.get("limite"), "50");
  assert.equal(new URLSearchParams(rutaListadoAdmin({ estado: "x" }).split("?")[1]).get("estado"), "activos");
  assert.equal(rutaSugerencias("a"), null);
  assert.match(rutaSugerencias("am", 8), /limite=8/);
  assert.deepEqual(valoresFaceta([{ valor: "A", cantidad: 1 }, "B", null]), ["A", "B"]);
});
