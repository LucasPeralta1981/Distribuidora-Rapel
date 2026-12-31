import test from "node:test";
import assert from "node:assert/strict";
import {
  confirmacionTienda,
  cuerpoLogistica,
  cuerpoTienda,
  estaEnTienda,
  hayFiltroTienda,
  horaValida,
  numeroPesos,
  resumenTienda,
} from "./disponibilidad.mjs";
import { FILTROS_ADMIN_VACIOS } from "./paginacion.mjs";

test("estaEnTienda: por defecto sí (no cambia la visibilidad de nada)", () => {
  assert.equal(estaEnTienda({}), true);
  assert.equal(estaEnTienda({ activo: true }), true);
  assert.equal(estaEnTienda({ activo: false }), false);
});

test("masivo: sin filtro ni selección no se permite", () => {
  assert.equal(hayFiltroTienda(FILTROS_ADMIN_VACIOS), false);
  assert.equal(hayFiltroTienda({ ...FILTROS_ADMIN_VACIOS, proveedor: "Impotools" }), true);
  assert.equal(hayFiltroTienda({ ...FILTROS_ADMIN_VACIOS, sin_sku: true }), true);
  assert.equal(hayFiltroTienda(FILTROS_ADMIN_VACIOS, ["A1"]), true);
});

test("cuerpo del masivo: filtros de la tabla o selección", () => {
  const filtros = { ...FILTROS_ADMIN_VACIOS, proveedor: "Impotools", categoria: "Herramientas", subcategoria: "Auto", marca: "EMTOP", buscar: "taladro", venta: "habilitada" };
  assert.deepEqual(cuerpoTienda(filtros, { accion: "sacar" }), {
    accion: "ocultar", dry_run: true, categoria: "Herramientas", rubro: "Auto", marca: "EMTOP",
    proveedor: "Impotools", texto: "taladro", venta: "habilitada",
  });
  assert.deepEqual(cuerpoTienda(filtros, { accion: "agregar", codigos: ["A1", "A1", " B2 "] }), {
    accion: "mostrar", dry_run: true, codigos: ["A1", "B2"],
  });
  const aplicar = cuerpoTienda(filtros, { accion: "agregar", codigos: ["A1"], dryRun: false });
  assert.equal(aplicar.dry_run, false);
  assert.equal(aplicar.motivo, "Agregar a la tienda (panel de productos)");
  assert.throws(() => cuerpoTienda(filtros, { accion: "borrar" }));
});

test("confirmación con conteo antes de aplicar", () => {
  const c = confirmacionTienda({ afectados: 1234, ya_estaban: 10 }, "sacar");
  assert.equal(c.puede, true);
  assert.match(c.texto, /^Vas a sacar de la tienda 1\.234 productos con los filtros actuales\. 10 ya estaban así/);
  assert.match(c.texto, /No se borran/);
  const sel = confirmacionTienda({ afectados: 1, ya_estaban: 0 }, "agregar", { seleccion: 3 });
  assert.match(sel.texto, /^Vas a agregar a la tienda 1 producto de los 3 seleccionados\./);
  const nada = confirmacionTienda({ afectados: 0, ya_estaban: 4 }, "agregar");
  assert.equal(nada.puede, false);
  assert.match(nada.texto, /No hay productos para agregar a la tienda/);
  assert.equal(resumenTienda({ modificados: 2 }, "sacar"), "Se sacaron 2 productos de la tienda.");
  assert.equal(resumenTienda({ modificados: 1 }, "agregar"), "Se agregó 1 producto a la tienda.");
});

test("logística: validación y cuerpo", () => {
  assert.equal(horaValida("12:00"), true);
  assert.equal(horaValida(""), true);
  assert.equal(horaValida("25:00"), false);
  assert.equal(numeroPesos("15.000"), 15000);
  assert.equal(numeroPesos("15000"), 15000);
  assert.equal(numeroPesos("$ 20.000,50"), 20000.5);
  const { cuerpo } = cuerpoLogistica([
    { proveedor: " Impotools ", alias: "", ciudad: "Olavarría", hora_corte: "11:00", plazo: "mismo_dia", texto_cliente: "a la tardecita", flete_bulto: "15.000" },
    { proveedor: "Matías Castelli", alias: "Castelli, M. Castelli", plazo: "dia_siguiente", flete_bulto: 0 },
  ], "2027-11-19\n");
  assert.equal(cuerpo.proveedores[0].proveedor, "Impotools");
  assert.equal(cuerpo.proveedores[0].flete_bulto, 15000);
  assert.deepEqual(cuerpo.proveedores[1].alias, ["Castelli", "M. Castelli"]);
  assert.deepEqual(cuerpo.feriados_extra, ["2027-11-19"]);
  assert.match(cuerpoLogistica([{ proveedor: "X", plazo: "mismo_dia" }]).error, /nombre/);
  assert.match(cuerpoLogistica([{ proveedor: "Icepar", plazo: "" }]).error, /plazo/);
  assert.match(cuerpoLogistica([{ proveedor: "Icepar", plazo: "mismo_dia", hora_corte: "9" }]).error, /HH:MM/);
  assert.match(cuerpoLogistica([{ proveedor: "Icepar", plazo: "mismo_dia" }, { proveedor: "icepar", plazo: "inmediato" }]).error, /repetido/);
  assert.match(cuerpoLogistica([], "31/12/2026").error, /AAAA-MM-DD/);
});
