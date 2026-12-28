import assert from "node:assert/strict";
import test from "node:test";

import {
  agregarItemAOpcion,
  cuerpoOpciones,
  detalleItems,
  esCombo,
  fechaCorta,
  leerPrecio,
  lineaWhatsAppItem,
  mensajeWhatsAppOferta,
  opcionVacia,
  opcionesDesdeServidor,
  opcionesPublicas,
  separarItemsPedido,
  textoBotonComprar,
  validarOpciones,
} from "./combos.mjs";

const COMBO1 = {
  id: "abc123abc123",
  nombre: "Combo 1: grasa + pistola",
  precio: 379900,
  items: [
    { codigo: "L60337", nombre: "Shell Gadus S2 V220 2 x 18 kg", cantidad: 1 },
    { codigo: "EGGN4001", nombre: "Pistola De Engrase", cantidad: 1 },
  ],
};

test("botón con precio en formato argentino", () => {
  assert.equal(textoBotonComprar(COMBO1), "Comprar · $\u00a0379.900");
  assert.equal(textoBotonComprar({}), "Comprar");
});

test("detalle de productos y fecha corta", () => {
  assert.equal(detalleItems(COMBO1.items), "1 x Shell Gadus S2 V220 2 x 18 kg + 1 x Pistola De Engrase");
  assert.equal(fechaCorta("2026-12-31"), "31/12");
  assert.equal(fechaCorta(null), "");
});

test("sólo opciones con id y precio", () => {
  assert.equal(opcionesPublicas({ opciones: [COMBO1, { id: "x", precio: 0 }, null] }).length, 1);
  assert.deepEqual(opcionesPublicas({}), []);
});

test("mensaje de WhatsApp de la oferta", () => {
  const texto = mensajeWhatsAppOferta({ titulo: "GRASA SHELL" }, COMBO1);
  assert.match(texto, /GRASA SHELL/);
  assert.match(texto, /Combo 1/);
  assert.match(texto, /Pistola De Engrase/);
});

test("carrito: combo vs producto", () => {
  const combo = { tipo: "combo", codigo: "combo-1-2", nombre: "Combo 1", cantidad: 2, subtotal: 759800,
    componentes: COMBO1.items };
  assert.ok(esCombo(combo));
  assert.ok(esCombo({ codigo: "combo-a-b" }));
  assert.ok(!esCombo({ codigo: "EGGN4001" }));
  assert.match(lineaWhatsAppItem(combo), /^• 2 x Combo 1 \(1 x Shell/);
  assert.match(lineaWhatsAppItem({ codigo: "P1", nombre: "Taladro", cantidad: 1, subtotal: 10 }), /código P1/);
});

test("pedido: separa renglones de combo", () => {
  const r = separarItemsPedido({
    items: [{ codigo: "P1" }, { codigo: "L60337", combo: { linea: 0 } }],
    combos: [{ nombre: "Combo 1" }],
  });
  assert.equal(r.sueltos.length, 1);
  assert.equal(r.renglonesCombo.length, 1);
  assert.equal(r.combos.length, 1);
});

test("leer precio escrito a mano", () => {
  assert.equal(leerPrecio("379.900"), 379900);
  assert.equal(leerPrecio("$ 379.900,50"), 379900.5);
  assert.equal(leerPrecio("519900"), 519900);
  assert.ok(Number.isNaN(leerPrecio("")));
});

test("validar y armar el cuerpo de las opciones", () => {
  let opcion = opcionVacia();
  assert.match(validarOpciones([opcion]), /nombre/);
  opcion = { ...opcion, nombre: "Sólo la grasa" };
  assert.match(validarOpciones([opcion]), /producto/);
  opcion = agregarItemAOpcion(opcion, { codigo: "L60337", nombre: "Grasa", venta_habilitada: false });
  opcion = agregarItemAOpcion(opcion, { codigo: "L60337", nombre: "Grasa" });
  assert.equal(opcion.items.length, 1);
  assert.equal(opcion.items[0].cantidad, "2");
  assert.ok(opcion.items[0].solo_consulta);
  assert.match(validarOpciones([opcion]), /precio/);
  opcion = { ...opcion, precio: "349.900", hasta: "2026-12-31" };
  assert.equal(validarOpciones([opcion]), "");
  assert.deepEqual(cuerpoOpciones([opcion]), {
    opciones: [{ nombre: "Sólo la grasa", precio: 349900, hasta: "2026-12-31",
      items: [{ codigo: "L60337", cantidad: 2 }] }],
  });
});

test("opciones que vienen del servidor conservan el id", () => {
  const [o] = opcionesDesdeServidor([{ ...COMBO1, hasta: null }]);
  assert.equal(o.id, "abc123abc123");
  assert.equal(o.precio, "379900");
  assert.equal(o.items[1].cantidad, "1");
  assert.equal(cuerpoOpciones([o]).opciones[0].id, "abc123abc123");
});
