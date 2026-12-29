import test from "node:test";
import assert from "node:assert/strict";
import {
  cuerpoCobranza,
  cuerpoConfiguracion,
  estadoCuenta,
  pesos,
  rutaCuentaCliente,
  textoSaldo,
  textoVencimiento,
  textoVencimientoFecha,
} from "./cuentaCorriente.mjs";

test("saldo en palabras", () => {
  assert.equal(textoSaldo(1500), "Debe $1.500,00");
  assert.equal(textoSaldo(-200), "A favor $200,00");
  assert.equal(textoSaldo(0), "Al día");
  assert.equal(pesos(-50), "-$50,00");
});

test("estado de la cuenta", () => {
  assert.equal(estadoCuenta({ habilitada: true, vencido: 10 }).texto, "Con vencidos");
  assert.equal(estadoCuenta({ habilitada: true, vencido: 0 }).texto, "Activa");
  assert.equal(estadoCuenta({ habilitada: false, marcada: false }).texto, "Pausada");
  assert.equal(estadoCuenta(null).texto, "Sin cuenta");
});

test("vencimientos", () => {
  assert.equal(textoVencimiento({ vencido: true, dias: 3 }), "Vencido hace 3 días");
  assert.equal(textoVencimiento({ vencido: true, dias: 1 }), "Vencido hace 1 día");
  assert.equal(textoVencimiento({ vencido: false, dias: 0 }), "Vence hoy");
  assert.equal(textoVencimiento({ vencido: false, dias: 12 }), "Vence en 12 días");
});

test("cobranza", () => {
  assert.deepEqual(cuerpoCobranza({ monto: "1.500,50", medio: "EFECTIVO", referencia: " recibo 12 " }).cuerpo,
    { monto: 1500.5, medio_pago: "EFECTIVO", referencia: "recibo 12" });
  assert.ok(cuerpoCobranza({ monto: "0", medio: "EFECTIVO" }).error);
  assert.equal(cuerpoCobranza({ monto: "1500.25", medio: "EFECTIVO" }).cuerpo.monto, 1500.25);
  assert.ok(cuerpoCobranza({ monto: "100", medio: "BITCOIN" }).error);
});

test("configuración", () => {
  assert.deepEqual(cuerpoConfiguracion({ habilitada: true, limite: "200.000", plazo: "" }).cuerpo,
    { habilitada: true, limite_credito: 200000, plazo_dias: 30, motivo: "" });
  assert.ok(cuerpoConfiguracion({ habilitada: true, limite: "0" }).error);
  assert.ok(cuerpoConfiguracion({ habilitada: false, limite: "0", plazo: "400" }).error);
  assert.equal(cuerpoConfiguracion({ habilitada: false, limite: "0", plazo: "15" }).cuerpo.plazo_dias, 15);
  assert.equal(rutaCuentaCliente("a@b.com"), "/admin/cuentas-corrientes?cliente=a%40b.com");
});

test("vencimiento desde fecha", () => {
  const ahora = Date.parse("2026-12-29T12:00:00Z");
  assert.equal(textoVencimientoFecha("2026-12-26T12:00:00Z", ahora), "Vencido hace 3 días");
  assert.equal(textoVencimientoFecha("2027-01-08T13:00:00Z", ahora), "Vence en 10 días");
  assert.equal(textoVencimientoFecha("x", ahora), "");
});
