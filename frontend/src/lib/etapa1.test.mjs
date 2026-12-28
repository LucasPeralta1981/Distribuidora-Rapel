import assert from "node:assert/strict";
import test from "node:test";
import {
  armarEvento,
  banderaActiva,
  codigoDeRutaProducto,
  desgloseIvaIncluido,
  rutaFacturaPedido,
  rutaRegistrable,
} from "./etapa1.mjs";

test("el IVA se informa incluido y no se suma al total", () => {
  assert.deepEqual(desgloseIvaIncluido(1210), { total: 1210, neto: 1000, iva: 210 });
  const d = desgloseIvaIncluido(99.99);
  assert.equal(d.total, 99.99);
  assert.equal(Math.round((d.neto + d.iva) * 100) / 100, 99.99);
  assert.deepEqual(desgloseIvaIncluido(-5), { total: 0, neto: 0, iva: 0 });
});

test("las funciones nuevas quedan apagadas sin variable", () => {
  assert.equal(banderaActiva(undefined), false);
  assert.equal(banderaActiva(""), false);
  assert.equal(banderaActiva("0"), false);
  assert.equal(banderaActiva("1"), true);
  assert.equal(banderaActiva("true"), true);
});

test("detecta la ficha de producto y excluye el panel", () => {
  assert.equal(codigoDeRutaProducto("/productos/ABC%20123"), "ABC 123");
  assert.equal(codigoDeRutaProducto("/productos"), null);
  assert.equal(rutaRegistrable("/admin/pedidos"), false);
  assert.equal(rutaRegistrable("/productos"), true);
});

test("arma eventos válidos y descarta los inválidos", () => {
  assert.deepEqual(armarEvento("busqueda", { termino: "  Aceite  SHELL ", ruta: "/productos?buscar=x" }, "abcdefgh12"), {
    tipo: "busqueda", session_id: "abcdefgh12", ruta: "/productos", termino: "aceite shell",
  });
  assert.equal(armarEvento("busqueda", { termino: "a" }, "abcdefgh12"), null);
  assert.equal(armarEvento("otro", {}, "abcdefgh12"), null);
  assert.equal(armarEvento("visita", {}, "x"), null);
});

test("la factura usa el documento del presupuesto", () => {
  assert.equal(rutaFacturaPedido("abc 1"), "/admin/presupuestos?pedido=abc%201&tipo=factura");
});
