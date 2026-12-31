import test from "node:test";
import assert from "node:assert/strict";
import {
  calcularEntrega,
  entregaInmediata,
  esHabil,
  feriadosDesdeRespuesta,
  horaLegible,
  momentoArgentina,
  nombreDia,
  resumenEntregaCarrito,
  siguienteHabil,
} from "./entregas.mjs";

// Argentina es UTC-3: 2027-01-05T10:00-03:00 = 13:00 UTC.
const enArgentina = (fecha, hora) => new Date(`${fecha}T${hora}:00-03:00`);
const PICHETTO = { plazo: "mismo_dia", hora_corte: "12:00", texto: "a la tarde (aprox. 17 h)", inmediata: false };
const CASTELLI = { plazo: "dia_siguiente", hora_corte: "", texto: "", inmediata: false };

test("momentoArgentina usa la hora de Buenos Aires, no la del navegador", () => {
  assert.deepEqual(momentoArgentina(new Date("2027-01-05T02:30:00Z")), { fecha: "2027-01-04", minutos: 23 * 60 + 30 });
  assert.deepEqual(momentoArgentina(enArgentina("2027-01-05", "11:59")), { fecha: "2027-01-05", minutos: 11 * 60 + 59 });
});

test("días hábiles: sin domingos ni feriados; el sábado cuenta", () => {
  assert.equal(esHabil("2027-01-02"), true); // sábado
  assert.equal(esHabil("2027-01-03"), false); // domingo
  assert.equal(esHabil("2027-01-01"), false); // Año Nuevo
  assert.equal(siguienteHabil("2026-12-31"), "2027-01-02");
  assert.equal(siguienteHabil("2027-02-06"), "2027-02-10"); // sábado -> salta domingo y Carnaval
  assert.equal(siguienteHabil("2027-01-04", ["2027-01-05"]), "2027-01-06");
});

test("mismo día: antes del corte llega hoy", () => {
  const r = calcularEntrega(PICHETTO, { ahora: enArgentina("2027-01-05", "10:15") });
  assert.equal(r.tipo, "hoy");
  assert.equal(r.titulo, "Llega hoy a la tarde (aprox. 17 h)");
  assert.equal(r.detalle, "Pedí antes de las 12 h y llega hoy a la tarde (aprox. 17 h).");
});

test("mismo día: después del corte llega mañana; el sábado después del corte, el lunes", () => {
  const martes = calcularEntrega(PICHETTO, { ahora: enArgentina("2027-01-05", "12:00") });
  assert.equal(martes.tipo, "manana");
  assert.equal(martes.detalle, "Pedido después de las 12 h: llega mañana a la tarde (aprox. 17 h).");
  const sabado = calcularEntrega(PICHETTO, { ahora: enArgentina("2027-01-09", "15:00") });
  assert.equal(sabado.tipo, "fecha");
  assert.equal(sabado.titulo, "Llega el lunes 11/1 a la tarde (aprox. 17 h)");
  const domingo = calcularEntrega(PICHETTO, { ahora: enArgentina("2027-01-10", "09:00") });
  assert.equal(domingo.titulo, "Llega mañana a la tarde (aprox. 17 h)");
  assert.equal(domingo.detalle, "Llega mañana a la tarde (aprox. 17 h).");
});

test("31/12 a la mañana: Año Nuevo y domingo no cuentan", () => {
  const r = calcularEntrega(PICHETTO, { ahora: enArgentina("2026-12-31", "09:38") });
  assert.equal(r.tipo, "hoy");
  const tarde = calcularEntrega(PICHETTO, { ahora: enArgentina("2026-12-31", "16:00") });
  assert.equal(tarde.titulo, "Llega el sábado 2/1 a la tarde (aprox. 17 h)");
});

test("día siguiente (Castelli)", () => {
  assert.equal(calcularEntrega(CASTELLI, { ahora: enArgentina("2027-01-05", "18:00") }).titulo, "Llega mañana");
  assert.equal(calcularEntrega(CASTELLI, { ahora: enArgentina("2027-01-09", "10:00") }).titulo, "Llega el lunes 11/1");
  const conCorte = calcularEntrega({ ...CASTELLI, hora_corte: "11:30" }, { ahora: enArgentina("2027-01-05", "09:00") });
  assert.equal(conCorte.detalle, "Pedí antes de las 11:30 h y llega mañana.");
});

test("inmediato y sin plazo", () => {
  assert.equal(calcularEntrega({ plazo: "inmediato", inmediata: true }).titulo, "Entrega inmediata");
  assert.equal(calcularEntrega(null), null);
  assert.equal(calcularEntrega({ plazo: "otro" }), null);
});

test("tarjeta: sólo 'Entrega inmediata' con stock propio o plazo inmediato", () => {
  assert.equal(entregaInmediata({ stock: 3 }), true);
  assert.equal(entregaInmediata({ stock: 0, entrega: { inmediata: true } }), true);
  assert.equal(entregaInmediata({ stock: 0, entrega: PICHETTO }), false);
  assert.equal(entregaInmediata({ stock: 5, venta_habilitada: false }), false);
  assert.equal(entregaInmediata({ stock: 5, solo_consulta: true }), false);
});

test("resumen del carrito: manda el artículo que más tarda", () => {
  const ahora = enArgentina("2027-01-05", "10:00");
  const items = [
    { codigo: "A", entrega: { plazo: "inmediato", inmediata: true } },
    { codigo: "B", entrega: PICHETTO },
    { codigo: "C", entrega: CASTELLI },
  ];
  const r = resumenEntregaCarrito(items, { ahora });
  assert.equal(r.titulo, "Todo llega mañana");
  assert.equal(r.aviso, "");
  const solo = resumenEntregaCarrito([items[1]], { ahora });
  assert.equal(solo.titulo, "Llega hoy a la tarde (aprox. 17 h)");
  const mixto = resumenEntregaCarrito([items[0], { codigo: "D" }], { ahora });
  assert.equal(mixto.titulo, "Entrega inmediata");
  assert.equal(mixto.aviso, "Algunos artículos se coordinan por WhatsApp.");
  assert.equal(resumenEntregaCarrito([{ codigo: "D" }], { ahora }), null);
});

test("textos y feriados", () => {
  assert.equal(horaLegible("12:00"), "12 h");
  assert.equal(horaLegible("9:05"), "9:05 h");
  assert.equal(horaLegible(""), "");
  assert.equal(nombreDia("2027-01-05", "2027-01-05"), "hoy");
  assert.equal(nombreDia("2027-01-06", "2027-01-05"), "mañana");
  assert.equal(nombreDia("2027-01-07", "2027-01-05"), "el jueves 7/1");
  const lista = feriadosDesdeRespuesta({ feriados: ["2027-11-19", "malo"] });
  assert.ok(lista.includes("2027-11-19"));
  assert.ok(lista.includes("2027-01-01"));
  assert.ok(!lista.includes("malo"));
});
