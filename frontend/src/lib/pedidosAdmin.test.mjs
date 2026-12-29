import assert from "node:assert/strict";
import test from "node:test";
import {
  colorEstadoPedido,
  combinarParaPreparar,
  esParaPreparar,
  ordenarParaPreparar,
  textoEstadoPedido,
} from "./pedidosAdmin.mjs";

test("PAGADO y PENDIENTE se preparan; el resto no", () => {
  assert.equal(esParaPreparar({ estado: "PAGADO" }), true);
  assert.equal(esParaPreparar({ estado: "pendiente" }), true);
  assert.equal(esParaPreparar({ estado: "PREPARANDO" }), false);
  assert.equal(esParaPreparar({ estado: "CANCELADO" }), false);
  assert.equal(esParaPreparar(null), false);
});

test("etiqueta y color de PAGADO", () => {
  assert.equal(textoEstadoPedido("PAGADO"), "Pagado · para preparar");
  assert.match(colorEstadoPedido("PAGADO"), /emerald/);
  assert.equal(textoEstadoPedido("PENDIENTE"), "Pendiente");
  assert.equal(textoEstadoPedido(""), "Sin estado");
});

test("pagados primero, manteniendo el orden del resto", () => {
  const lista = [{ _id: "a", estado: "PENDIENTE" }, { _id: "b", estado: "PAGADO" }, { _id: "c", estado: "PENDIENTE" }, { _id: "d", estado: "PAGADO" }];
  assert.deepEqual(ordenarParaPreparar(lista).map((p) => p._id), ["b", "d", "a", "c"]);
  assert.deepEqual(ordenarParaPreparar(undefined), []);
});

test("combina listados sin repetir y descarta los que no se preparan", () => {
  const pendientes = [{ _id: "1", estado: "PENDIENTE" }];
  const todos = [
    { _id: "1", estado: "PENDIENTE" },
    { _id: "6b32b0593182c8ed0953ff0b", estado: "PAGADO", estado_pago: "APROBADO", total: 484 },
    { _id: "3", estado: "ENTREGADO" },
    { _id: "4", estado: "CANCELADO" },
  ];
  assert.deepEqual(combinarParaPreparar(pendientes, todos).map((p) => p._id), ["6b32b0593182c8ed0953ff0b", "1"]);
  assert.deepEqual(combinarParaPreparar(null, {}), []);
});

test("Devolver: sólo pedidos con pago aprobado", async () => {
  const { puedeDevolver, esPagoDevuelto } = await import("./pedidosAdmin.mjs");
  assert.equal(puedeDevolver({ estado: "PAGADO", estado_pago: "APROBADO" }), true);
  assert.equal(puedeDevolver({ estado: "ENTREGADO", estado_pago: "aprobado" }), true);
  assert.equal(puedeDevolver({ estado: "PENDIENTE", estado_pago: "PENDIENTE" }), false);
  assert.equal(puedeDevolver({ estado: "CANCELADO", estado_pago: "DEVUELTO" }), false);
  assert.equal(puedeDevolver(null), false);
  assert.equal(esPagoDevuelto({ estado_pago: "DEVUELTO" }), true);
});

test("Devolver: motivo obligatorio y si repone stock", async () => {
  const { cuerpoDevolucion } = await import("./pedidosAdmin.mjs");
  assert.ok(cuerpoDevolucion("  ab ", true).error);
  assert.ok(cuerpoDevolucion(null, true).error);
  assert.deepEqual(cuerpoDevolucion("  Cliente arrepentido ", true).cuerpo, { motivo: "Cliente arrepentido", devolver_stock: true });
  assert.deepEqual(cuerpoDevolucion("Producto dañado", false).cuerpo, { motivo: "Producto dañado", devolver_stock: false });
});
