import assert from "node:assert/strict";
import test from "node:test";
import {
  FORM_VACIO,
  alcanceRegla,
  aplicarPiso,
  cuerpoRegla,
  especificidad,
  formDesdeRegla,
  ordenarReglas,
  palabras,
  precioPorRegla,
  resumenVistaPrevia,
  validarRegla,
} from "./reglasMayorista.mjs";

test("25 % sobre la lista EMTOP redondea a peso como el servidor", () => {
  assert.equal(precioPorRegla(11538, 25), 8654);
  assert.equal(precioPorRegla(4583, 25), 3437);
  assert.equal(precioPorRegla(67476, 25), 50607);
  assert.equal(precioPorRegla(100000, 15), 85000);
  assert.equal(precioPorRegla(3, 25), 2); // 2,25 → 2
  assert.equal(precioPorRegla(2, 25), 2); // 1,5 → 2 (mitad hacia arriba)
});

test("nunca debajo del costo", () => {
  assert.deepEqual(aplicarPiso(7500, 9000.4), { valor: 9001, topeado: true });
  assert.deepEqual(aplicarPiso(8654, 7894.63), { valor: 8654, topeado: false });
  assert.deepEqual(aplicarPiso(8654, null), { valor: 8654, topeado: false });
});

test("palabras y especificidad", () => {
  assert.deepEqual(palabras(" Batería, Inalámbrico ,, "), ["bateria", "inalambrico"]);
  assert.equal(especificidad({ marca: "EMTOP" }), 0);
  assert.equal(especificidad({ marca: "EMTOP", categoria: "Herramientas", contiene: "batería" }), 2);
});

test("validación y cuerpo", () => {
  assert.match(validarRegla(FORM_VACIO), /marca/);
  assert.match(validarRegla({ marca: "EMTOP", porcentaje: "95" }), /90/);
  assert.equal(validarRegla({ marca: "EMTOP", porcentaje: "25" }), "");
  const cuerpo = cuerpoRegla({ ...FORM_VACIO, marca: " EMTOP ", porcentaje: "15", contiene: "batería" });
  assert.equal(cuerpo.marca, "EMTOP");
  assert.equal(cuerpo.porcentaje, 15);
  assert.equal(formDesdeRegla({ marca: "EMTOP", porcentaje: 25 }).porcentaje, "25");
});

test("textos del panel", () => {
  assert.equal(alcanceRegla({ marca: "EMTOP" }), "EMTOP · toda la marca");
  assert.equal(alcanceRegla({ marca: "EMTOP", contiene: "batería" }), "EMTOP · nombre con: batería");
  const texto = resumenVistaPrevia({ aplica: 440, con_precio_manual: 1, gana_otra_regla: 0, topeados_por_costo: 2, sin_costo: 0 });
  assert.match(texto, /440 productos/);
  assert.match(texto, /manual/);
  assert.match(texto, /costo/);
  const orden = ordenarReglas([{ marca: "EMTOP", contiene: "batería" }, { marca: "EMTOP" }, { marca: "Bahco" }]);
  assert.deepEqual(orden.map((r) => r.contiene || r.marca), ["Bahco", "EMTOP", "batería"]);
});
