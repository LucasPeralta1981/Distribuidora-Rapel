import assert from "node:assert/strict";
import test from "node:test";
import {
  MENSAJE_SIN_CONFIGURAR,
  cuitValido,
  facturaEmitida,
  fechaArca,
  letraFactura,
  pendienteDeVerificar,
  problemaReceptor,
  puedeFacturarArca,
  textoEstadoArca,
  textoFacturaArca,
} from "./facturaArca.mjs";

test("letra según emisor y cliente", () => {
  assert.equal(letraFactura("RESPONSABLE_INSCRIPTO", "RESPONSABLE_INSCRIPTO"), "A");
  assert.equal(letraFactura("RESPONSABLE_INSCRIPTO", "MONOTRIBUTO"), "A");
  assert.equal(letraFactura("RESPONSABLE_INSCRIPTO", "CONSUMIDOR_FINAL"), "B");
  assert.equal(letraFactura("RESPONSABLE_INSCRIPTO", "EXENTO"), "B");
  assert.equal(letraFactura("MONOTRIBUTO", "RESPONSABLE_INSCRIPTO"), "C");
  assert.equal(letraFactura("EXENTO", "CONSUMIDOR_FINAL"), "C");
  assert.equal(letraFactura("", "CONSUMIDOR_FINAL"), "");
});

test("CUIT con dígito verificador", () => {
  assert.equal(cuitValido("20-11111111-2"), true);
  assert.equal(cuitValido("30712345671"), true);
  assert.equal(cuitValido("30712345675"), false);
  assert.equal(cuitValido("123"), false);
});

test("problemas del formulario", () => {
  assert.equal(problemaReceptor("B", { condicion_iva_receptor: "CONSUMIDOR_FINAL", doc_tipo: "SIN_IDENTIFICAR" }), "");
  assert.equal(problemaReceptor("A", { condicion_iva_receptor: "RESPONSABLE_INSCRIPTO", doc_tipo: "CUIT", doc_nro: "30-71234567-1" }), "");
  assert.match(problemaReceptor("A", { condicion_iva_receptor: "RESPONSABLE_INSCRIPTO", doc_tipo: "DNI", doc_nro: "28123456" }), /CUIT/);
  assert.match(problemaReceptor("B", { condicion_iva_receptor: "CONSUMIDOR_FINAL", doc_tipo: "DNI", doc_nro: "12" }), /DNI/);
  assert.match(problemaReceptor("B", { condicion_iva_receptor: "EXENTO", doc_tipo: "SIN_IDENTIFICAR" }), /consumidor final/);
});

test("botón sólo en pedidos pagados sin CAE", () => {
  assert.equal(puedeFacturarArca({ estado: "PAGADO", estado_pago: "APROBADO" }), true);
  assert.equal(puedeFacturarArca({ estado: "PENDIENTE", estado_pago: "PENDIENTE" }), false);
  assert.equal(puedeFacturarArca({ estado: "CANCELADO", estado_pago: "APROBADO" }), false);
  const emitido = { estado: "ENTREGADO", estado_pago: "APROBADO", arca: { estado: "EMITIDA", cae: "761", letra: "B", numero_fiscal: "00003-00000023" } };
  assert.equal(puedeFacturarArca(emitido), false);
  assert.equal(facturaEmitida(emitido), true);
  assert.equal(textoFacturaArca(emitido), "Factura B 00003-00000023");
  assert.equal(textoFacturaArca({}), "");
  assert.equal(pendienteDeVerificar({ arca: { estado: "VERIFICAR" } }), true);
  assert.equal(puedeFacturarArca({ estado: "PAGADO", estado_pago: "APROBADO", arca: { estado: "VERIFICAR" } }), true);
});

test("estado de ARCA para el panel", () => {
  assert.equal(textoEstadoArca({ configurado: false }), MENSAJE_SIN_CONFIGURAR);
  assert.equal(MENSAJE_SIN_CONFIGURAR, "Falta configurar ARCA");
  assert.match(textoEstadoArca({ configurado: true, produccion: false, punto_venta: 3 }), /Homologación.*Punto de venta 3/);
  assert.equal(textoEstadoArca(null), "");
  assert.equal(fechaArca("20270108"), "08/01/2027");
});
