import test from "node:test";
import assert from "node:assert/strict";
import {
  accionesPedido,
  detallePagoSugerido,
  etiquetaAccion,
  grupoInicial,
  idCorto,
  numeroWhatsApp,
  rutaFichaPedido,
  solicitudesPendientes,
  textoAntiguedad,
  textoEntrega,
  textoPago,
  tipoCliente,
  urgenciaCobro,
  whatsappCliente,
} from "./bandejaHoy.mjs";

test("acciones rápidas según estado y pago", () => {
  assert.deepEqual(accionesPedido({ estado: "PENDIENTE", estado_pago: "PENDIENTE" }), ["cobrar", "preparar"]);
  assert.deepEqual(accionesPedido({ estado: "PAGADO", estado_pago: "APROBADO" }), ["preparar"]);
  assert.deepEqual(accionesPedido({ estado: "PREPARANDO", estado_pago: "APROBADO" }), ["despachar"]);
  assert.deepEqual(accionesPedido({ estado: "DESPACHADO", estado_pago: "PENDIENTE" }), ["cobrar", "entregar"]);
  assert.deepEqual(accionesPedido({ estado: "ENTREGADO", estado_pago: "APROBADO" }), []);
  assert.deepEqual(accionesPedido({ estado: "ENTREGADO", estado_pago: "PENDIENTE" }), ["cobrar"]);
  assert.deepEqual(accionesPedido({ estado: "CANCELADO", estado_pago: "PENDIENTE" }), []);
  assert.deepEqual(accionesPedido({ estado: "CANCELADO", estado_pago: "DEVUELTO" }), []);
  assert.deepEqual(accionesPedido({}), ["cobrar", "preparar"]);
  assert.deepEqual(accionesPedido({ estado: "PENDIENTE", estado_pago: "CUENTA_CORRIENTE" }), ["preparar"]);
});

test("etiquetas distintas para retiro y envío", () => {
  assert.equal(etiquetaAccion("despachar", { tipo_entrega: "RETIRO" }), "Listo para retirar");
  assert.equal(etiquetaAccion("despachar", { tipo_entrega: "ENVIO" }), "Despachar");
  assert.equal(etiquetaAccion("entregar", { tipo_entrega: "ENVIO" }), "Entregado");
  assert.equal(etiquetaAccion("entregar", {}), "Retirado");
  assert.equal(textoEntrega({ tipo_entrega: "ENVIO", direccion_envio: "Rodríguez 123" }), "Envío a Rodríguez 123");
  assert.equal(textoEntrega({ tipo_entrega: "RETIRO" }), "Retira en el local");
});

test("antigüedad y urgencia de cobro", () => {
  assert.equal(textoAntiguedad(0.4), "recién");
  assert.equal(textoAntiguedad(5.7), "hace 5 h");
  assert.equal(textoAntiguedad(30), "hace 1 día");
  assert.equal(textoAntiguedad(80), "hace 3 días");
  assert.equal(textoAntiguedad(null), "");
  assert.equal(urgenciaCobro(80), "alta");
  assert.equal(urgenciaCobro(30), "media");
  assert.equal(urgenciaCobro(2), "baja");
});

test("WhatsApp del cliente con números argentinos", () => {
  assert.equal(numeroWhatsApp("2494 318727"), "5492494318727");
  assert.equal(numeroWhatsApp("0249 15 431-8727"), "5492494318727");
  assert.equal(numeroWhatsApp("2494 15 318727"), "5492494318727");
  assert.equal(numeroWhatsApp("+54 9 249 431 8727"), "5492494318727");
  assert.equal(numeroWhatsApp("11 2345-6789"), "5491123456789");
  assert.equal(numeroWhatsApp("1234"), "");
  assert.equal(numeroWhatsApp(""), "");
  assert.equal(whatsappCliente("", "hola"), "");
  assert.equal(whatsappCliente("2494318727", "Hola Juan"), "https://wa.me/5492494318727?text=Hola%20Juan");
});

test("textos cortos", () => {
  assert.equal(idCorto("6b341597f1c5c2c4d9c58950"), "D9C58950");
  assert.equal(tipoCliente("B2B"), "Taller/Comercio");
  assert.equal(tipoCliente("B2C"), "Particular");
  assert.equal(tipoCliente(undefined), "Particular");
  assert.equal(textoPago("APROBADO"), "Pagado");
  assert.equal(textoPago("PENDIENTE"), "Sin pagar");
  assert.equal(textoPago("DEVUELTO"), "Pago devuelto");
  assert.equal(rutaFichaPedido("abc"), "/admin/pedidos/abc");
  assert.ok(detallePagoSugerido("EFECTIVO").length >= 5);
  assert.equal(detallePagoSugerido("MERCADOPAGO"), "Cobrado en mercado pago");
});

test("grupo inicial: el primero con pedidos", () => {
  assert.equal(grupoInicial({ nuevos: { total: 0 }, para_preparar: { total: 2 } }), "para_preparar");
  assert.equal(grupoInicial({}), "nuevos");
});

test("solicitudes de Taller/Comercio pendientes, la más vieja primero", () => {
  const lista = solicitudesPendientes([
    { email: "b", tipo: "B2C", solicitud_mayorista: { estado: "PENDIENTE", fecha: "2026-12-29T10:00:00Z" } },
    { email: "a", tipo: "B2C", solicitud_mayorista: { estado: "PENDIENTE", fecha: "2026-12-28T10:00:00Z" } },
    { email: "c", tipo: "B2C", solicitud_mayorista: { estado: "RECHAZADA" } },
    { email: "d", tipo: "B2B", solicitud_mayorista: { estado: "PENDIENTE" } },
    { email: "e", tipo: "B2C" },
  ]);
  assert.deepEqual(lista.map((c) => c.email), ["a", "b"]);
  assert.deepEqual(solicitudesPendientes(null), []);
});
