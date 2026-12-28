import assert from "node:assert/strict";
import test from "node:test";
import {
  codigoError,
  etiquetaIntegridad,
  medioInicial,
  motivoValido,
  nivelRiesgo,
  nombreMedio,
  textoError,
  validarComprobante,
} from "./etapa4.mjs";

test("textoError entiende texto, listas y objetos del backend", () => {
  assert.equal(textoError("Falla"), "Falla");
  assert.equal(textoError([{ msg: "a" }, { msg: "b" }]), "a. b");
  assert.equal(textoError({ codigo: "EMAIL_NO_VERIFICADO", mensaje: "Verificá" }), "Verificá");
  assert.equal(textoError(null, "x"), "x");
  assert.equal(codigoError({ codigo: "EMAIL_NO_VERIFICADO" }), "EMAIL_NO_VERIFICADO");
  assert.equal(codigoError("texto"), "");
});

test("medio inicial respeta lo disponible (Mercado Pago oculto si no está)", () => {
  const metodos = [{ codigo: "EFECTIVO" }, { codigo: "TRANSFERENCIA" }];
  assert.equal(medioInicial(metodos, "MERCADOPAGO"), "EFECTIVO");
  assert.equal(medioInicial(metodos, "TRANSFERENCIA"), "TRANSFERENCIA");
  assert.equal(medioInicial([], "EFECTIVO"), "");
  assert.equal(nombreMedio("cuenta_corriente"), "Cuenta corriente");
});

test("valida el comprobante antes de subirlo", () => {
  assert.match(validarComprobante(null), /Elegí/);
  assert.match(validarComprobante({ size: 6 * 1024 * 1024, type: "application/pdf" }), /5 MB/);
  assert.match(validarComprobante({ size: 10, type: "application/zip" }), /PDF/);
  assert.equal(validarComprobante({ size: 10, type: "image/png" }), "");
});

test("motivo obligatorio, riesgo e integridad", () => {
  assert.equal(motivoValido("ok"), false);
  assert.equal(motivoValido("Transferencia acreditada"), true);
  assert.equal(nivelRiesgo(80).texto, "Alto");
  assert.equal(nivelRiesgo(45).texto, "Medio");
  assert.equal(nivelRiesgo(0).texto, "Bajo");
  assert.equal(etiquetaIntegridad("ALTERADO"), "¡Importes alterados!");
});
