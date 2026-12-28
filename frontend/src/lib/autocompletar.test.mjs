import test from "node:test";
import assert from "node:assert/strict";
import {
  armarDireccionEnvio,
  datosCheckoutDesdePerfil,
  datosClienteFormulario,
  disponibilidadCorta,
  filtrarClientes,
  filtrarNombres,
  itemDesdeProducto,
  itemsDeRespuesta,
  ordenarProductos,
  precioTienda,
  rutaListadoAdminSugerencias,
  rutaSugerenciasAdmin,
  rutaSugerenciasTienda,
  siguienteIndice,
  terminoValido,
} from "./autocompletar.mjs";

test("mínimo de 2 caracteres y rutas", () => {
  assert.equal(terminoValido(" a "), false);
  assert.equal(rutaSugerenciasAdmin("a"), null);
  assert.equal(rutaSugerenciasTienda(""), null);
  assert.equal(rutaSugerenciasAdmin(" amol ", { limite: 50 }), "/productos/admin/sugerencias?q=amol&limite=20&estado=activos");
  const listado = new URLSearchParams(rutaListadoAdminSugerencias("bateria", { estado: "todos" }).split("?")[1]);
  assert.equal(listado.get("buscar"), "bateria");
  assert.equal(listado.get("facetas"), "false");
  assert.equal(listado.get("estado"), "todos");
  assert.equal(listado.get("limite"), "10");
  const tienda = new URLSearchParams(rutaSugerenciasTienda("aceite shell").split("?")[1]);
  assert.equal(tienda.get("buscar"), "aceite shell");
  assert.equal(tienda.get("limite"), "6");
  assert.equal(tienda.get("facetas"), "false");
});

test("navegación con flechas da la vuelta", () => {
  assert.equal(siguienteIndice(-1, 1, 3), 0);
  assert.equal(siguienteIndice(-1, -1, 3), 2);
  assert.equal(siguienteIndice(2, 1, 3), 0);
  assert.equal(siguienteIndice(0, -1, 3), 2);
  assert.equal(siguienteIndice(0, 1, 0), -1);
});

test("código exacto primero, sin acentos", () => {
  const lista = [
    { codigo: "X1", nombre: "Kit con batería EMYH1350" },
    { codigo: "EMYH13501", nombre: "Otra" },
    { codigo: "EMYH1350", sku: "", nombre: "Amoladora" },
  ];
  assert.deepEqual(ordenarProductos(lista, "emyh1350").map((p) => p.codigo), ["EMYH1350", "EMYH13501", "X1"]);
  const nombres = [{ codigo: "A", nombre: "Kit batería" }, { codigo: "B", nombre: "Batería 20V" }];
  assert.deepEqual(ordenarProductos(nombres, "bateria").map((p) => p.codigo), ["B", "A"]);
  assert.equal(ordenarProductos(Array.from({ length: 30 }, (_, i) => ({ codigo: `C${i}` })), "c", 10).length, 10);
  assert.deepEqual(itemsDeRespuesta({ items: [1] }), [1]);
  assert.deepEqual(itemsDeRespuesta([2]), [2]);
  assert.deepEqual(itemsDeRespuesta(null), []);
});

test("precio en la tienda: solo consulta y sin precio dicen Consultar", () => {
  assert.equal(precioTienda({ venta_habilitada: false, precio: 100 }).tipo, "consulta");
  assert.equal(precioTienda({ solo_consulta: true }).tipo, "consulta");
  assert.equal(precioTienda({ precio: null }).tipo, "consulta");
  assert.deepEqual(precioTienda({ precio: 1500, precio_tipo: "MAYORISTA" }), { tipo: "precio", valor: 1500, mayorista: true });
  assert.equal(disponibilidadCorta({ stock: 3 }).texto, "Stock 3");
  assert.equal(disponibilidadCorta({ stock: 0, a_pedido: true }).tipo, "pedido");
  assert.equal(disponibilidadCorta({ stock: 0 }).tipo, "sin");
  assert.equal(disponibilidadCorta({ solo_consulta: true, stock: 5 }).tipo, "consulta");
});

test("ítem desde producto: SKU visible, precio 0 si es de consulta", () => {
  assert.deepEqual(itemDesdeProducto({ codigo: "I1", sku: "S1", nombre: "Llave", marca: "EMTOP", precio: 900 }), {
    codigo: "S1", codigo_interno: "I1", nombre: "Llave", marca: "EMTOP", cantidad: 1, precio: 900,
  });
  assert.equal(itemDesdeProducto({ codigo: "A", precio: 500, venta_habilitada: false }).precio, 0);
});

test("clientes por nombre, email o CUIT; sin administradores", () => {
  const lista = [
    { nombre: "José Pérez", email: "jose@x.com", cuit: "20-12345678-6" },
    { nombre: "Ana Gómez", email: "ana@taller.com", empresa: "Taller Sur", direccion: "Mitre 1", localidad: "Tandil", provincia: "Buenos Aires" },
    { nombre: "Admin", email: "admin@rapel.com", rol: "ADMIN" },
  ];
  assert.deepEqual(filtrarClientes(lista, "jose").map((c) => c.email), ["jose@x.com"]);
  assert.deepEqual(filtrarClientes(lista, "taller").map((c) => c.email), ["ana@taller.com"]);
  assert.deepEqual(filtrarClientes(lista, "12345678").map((c) => c.email), ["jose@x.com"]);
  assert.deepEqual(filtrarClientes(lista, "admin"), []);
  assert.deepEqual(datosClienteFormulario(lista[1]), {
    nombre: "Taller Sur", cuit: "", telefono: "", email: "ana@taller.com", direccion: "Mitre 1, Tandil, Buenos Aires",
  });
  assert.deepEqual(filtrarNombres(["Impotools", "impotools", "Otro", "Distribuidora Imp"], "imp"), ["Impotools", "Distribuidora Imp"]);
});

test("checkout: datos de la cuenta y dirección armada", () => {
  const d = datosCheckoutDesdePerfil({ nombre: "Lucas", email: "l@x.com", telefono: "2494", direccion: "string", localidad: "Tandil" });
  assert.equal(d.calle, "");
  assert.equal(d.localidad, "Tandil");
  assert.equal(d.telefono, "2494");
  assert.deepEqual(datosCheckoutDesdePerfil(null).nombre, "");
  assert.equal(armarDireccionEnvio({ calle: "Mitre 1", localidad: "Tandil", provincia: "Buenos Aires", codigo_postal: "7000" }), "Mitre 1, Tandil, Buenos Aires, CP 7000");
  assert.equal(armarDireccionEnvio({ calle: "x".repeat(400) }).length, 300);
});
