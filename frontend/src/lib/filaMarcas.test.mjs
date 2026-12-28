import assert from "node:assert/strict";
import test from "node:test";
import { marcasParaFila, mismaMarca, rubroConFilaMarcas } from "./filaMarcas.mjs";

const LUBRICANTES = [
  { valor: "Pyroil", cantidad: 2 },
  { valor: "Shell", cantidad: 219 },
  { valor: "Valvoline", cantidad: 103 },
  { valor: "YPF", cantidad: 76 },
];

test("fila de marcas: sólo en los rubros elegidos (sin importar tildes ni mayúsculas)", () => {
  assert.equal(rubroConFilaMarcas("Lubricantes"), true);
  assert.equal(rubroConFilaMarcas("neumaticos"), true);
  assert.equal(rubroConFilaMarcas("Repuestos"), false);
  assert.equal(rubroConFilaMarcas(""), false);
  assert.equal(marcasParaFila("Repuestos", LUBRICANTES), null);
  assert.equal(marcasParaFila("", LUBRICANTES), null);
});

test("fila de marcas: de más a menos productos, sin marcas vacías ni genéricas", () => {
  const fila = marcasParaFila("Lubricantes", [...LUBRICANTES, { valor: "Genérico", cantidad: 4 }, { valor: "Motul", cantidad: 0 }]);
  assert.deepEqual(fila.map((m) => m.valor), ["Shell", "Valvoline", "YPF", "Pyroil"]);
});

test("fila de marcas: una sola marca o demasiadas no muestran fila", () => {
  assert.equal(marcasParaFila("Grasas", [{ valor: "Shell", cantidad: 3 }]), null);
  const muchas = Array.from({ length: 20 }, (_, i) => ({ valor: `M${i}`, cantidad: 1 }));
  assert.equal(marcasParaFila("Lubricantes", muchas), null);
});

test("fila de marcas: la marca elegida aparece aunque no venga en las facetas", () => {
  const fila = marcasParaFila("Lubricantes", LUBRICANTES, "Motul");
  assert.equal(fila.at(-1).valor, "Motul");
  assert.equal(marcasParaFila("Lubricantes", LUBRICANTES, "shell").length, 4);
  assert.equal(mismaMarca("YPF", " ypf "), true);
});
