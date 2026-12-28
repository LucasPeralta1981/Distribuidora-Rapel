import assert from "node:assert/strict";
import test from "node:test";
import {
  aplicarDescuento,
  estadoSinAcceso,
  nombreMes,
  ofertaMasBarata,
  pesos,
  resumenCambio,
  totalProyectado,
  validarGasto,
  valorComparable,
} from "./etapa2.mjs";

test("compara ofertas por costo y si falta por precio", () => {
  const ofertas = [{ id: 1, costo: 700 }, { id: 2, costo: null, precio: 650 }, { id: 3 }];
  assert.equal(valorComparable(ofertas[1]), 650);
  assert.equal(valorComparable(ofertas[2]), null);
  assert.equal(ofertaMasBarata(ofertas).id, 2);
  assert.equal(ofertaMasBarata([]), null);
});

test("valida gastos", () => {
  assert.equal(validarGasto({ categoria: "fijos", monto: 100, fecha: "2026-12-01" }), "");
  assert.match(validarGasto({ categoria: "joyas", monto: 100, fecha: "2026-12-01" }), /categoría/);
  assert.match(validarGasto({ categoria: "fijos", monto: 0, fecha: "2026-12-01" }), /monto/);
  assert.match(validarGasto({ categoria: "fijos", monto: 5, fecha: "2026-12-01", recurrente: true, hasta: "2026-01-01" }), /hasta/);
});

test("descuentos, estados y formatos", () => {
  assert.equal(aplicarDescuento(1000, 10), 900);
  assert.equal(aplicarDescuento(1000, 200), 100);
  assert.equal(estadoSinAcceso("bloqueado"), true);
  assert.equal(estadoSinAcceso("MAYORISTA"), false);
  assert.equal(nombreMes("2026-11"), "nov 2026");
  assert.equal(pesos(null), "—");
  assert.equal(totalProyectado([{ ventas: 100.5 }, { ventas: 200 }]), 300.5);
});

test("resume cambios de auditoría", () => {
  assert.equal(resumenCambio({ antes: { precio: 100 }, despues: { precio: 120 } }), "precio: 100 → 120");
  assert.equal(resumenCambio({ antes: null, despues: {} }), "alta");
});
