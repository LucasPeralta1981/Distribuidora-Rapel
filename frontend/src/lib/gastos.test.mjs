import test from "node:test";
import assert from "node:assert/strict";
import { cuerpoGasto, formularioDesde, ivaContenido, leerImporte, mesActual, moverMes, nombreMesLargo, primerDiaDe } from "./gastos.mjs";

test("importes en formato argentino", () => {
  assert.equal(leerImporte("24.200,50"), 24200.5);
  assert.equal(leerImporte("$ 1500"), 1500);
  assert.equal(leerImporte("1500.25"), 1500.25);
  assert.ok(Number.isNaN(leerImporte("")));
  assert.equal(ivaContenido("24.200"), "4200");
  assert.equal(ivaContenido("0"), "");
});

test("cuerpo del gasto", () => {
  const ok = cuerpoGasto({ fecha: "2026-12-05", categoria: "internet", importe_total: "24.200", iva: "4.200", medio_pago: "DEBITO", fijo_mensual: true });
  assert.deepEqual(ok.cuerpo, { fecha: "2026-12-05", categoria: "internet", proveedor: "", descripcion: "", importe_total: 24200, iva: 4200, medio_pago: "DEBITO", comprobante: null, fijo_mensual: true });
  assert.equal(cuerpoGasto({ fecha: "2026-12-05", categoria: "x", importe_total: "100", iva: "" }).cuerpo.iva, null);
  assert.ok(cuerpoGasto({ fecha: "", categoria: "x", importe_total: "1" }).error);
  assert.ok(cuerpoGasto({ fecha: "2026-12-05", categoria: "", importe_total: "1" }).error);
  assert.ok(cuerpoGasto({ fecha: "2026-12-05", categoria: "x", importe_total: "0" }).error);
  assert.ok(cuerpoGasto({ fecha: "2026-12-05", categoria: "x", importe_total: "100", iva: "150" }).error);
});

test("formulario desde un gasto guardado", () => {
  assert.equal(formularioDesde({ importe_total: 1500.5, iva: null }).importe_total, "1500,5");
  assert.equal(formularioDesde({ importe_total: 1500.5, iva: null }).iva, "");
});

test("meses", () => {
  assert.equal(mesActual(new Date("2027-01-01T02:00:00Z")), "2026-12");
  assert.equal(moverMes("2026-12", 1), "2027-01");
  assert.equal(moverMes("2026-01", -1), "2025-12");
  assert.equal(nombreMesLargo("2026-12"), "diciembre 2026");
  assert.equal(primerDiaDe("2026-10", "2026-12"), "2026-10-01");
});
