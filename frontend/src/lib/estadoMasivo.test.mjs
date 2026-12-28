import assert from "node:assert/strict";
import test from "node:test";

import {
  ACCIONES_ESTADO,
  confirmacionEstadoMasivo,
  conteosCategorias,
  cuerpoEstadoMasivo,
  esCategoriaSoloConsulta,
  etiquetaConCantidad,
  hayFiltro,
  resumenEstadoMasivo,
  rubrosDesdeRespuesta,
  rutaRubros,
  validarEstadoMasivo,
} from "./estadoMasivo.mjs";
import { FILTROS_ADMIN_VACIOS, rutaListadoAdmin } from "./paginacion.mjs";

test("acciones disponibles", () => {
  assert.deepEqual(ACCIONES_ESTADO.map((a) => a.valor), ["habilitar_venta", "solo_consulta", "mostrar", "ocultar"]);
});

test("ruta de rubros por categoría", () => {
  const ruta = rutaRubros(" Repuestos ");
  const query = new URLSearchParams(ruta.split("?")[1]);
  assert.ok(ruta.startsWith("/productos/admin/opciones?"));
  assert.equal(query.get("categoria"), "Repuestos");
  assert.equal(query.get("solo"), "rubros");
  assert.equal(query.get("estado"), null);
  assert.equal(new URLSearchParams(rutaRubros("Repuestos", "inactivos").split("?")[1]).get("estado"), "inactivos");
});

test("rubros desde la respuesta: null si el backend es viejo", () => {
  assert.equal(rubrosDesdeRespuesta({ categorias: ["Repuestos"], tipos: ["FRENOS"] }), null);
  assert.equal(rubrosDesdeRespuesta(null), null);
  assert.deepEqual(
    rubrosDesdeRespuesta({ rubros: [{ valor: "FRENOS", cantidad: 3876 }, { valor: "" }, "JUNTAS"] }),
    [{ valor: "FRENOS", cantidad: 3876 }, { valor: "JUNTAS", cantidad: null }],
  );
});

test("etiquetas con cantidad y conteos de categorías", () => {
  assert.equal(etiquetaConCantidad({ valor: "FRENOS", cantidad: 3876 }), "FRENOS (3.876)");
  assert.equal(etiquetaConCantidad({ valor: "JUNTAS", cantidad: null }), "JUNTAS");
  assert.equal(etiquetaConCantidad("Repuestos"), "Repuestos");
  assert.deepEqual(conteosCategorias({ conteos: { categorias: [{ valor: "Repuestos", cantidad: 29130 }] } }), { Repuestos: 29130 });
  assert.deepEqual(conteosCategorias({}), {});
});

test("aceites y neumáticos siempre sólo consulta", () => {
  assert.equal(esCategoriaSoloConsulta("Lubricantes"), true);
  assert.equal(esCategoriaSoloConsulta("Neumáticos"), true);
  assert.equal(esCategoriaSoloConsulta("NEUMATICOS"), true);
  assert.equal(esCategoriaSoloConsulta("Repuestos"), false);
});

test("cuerpo del pedido", () => {
  const filtro = { categoria: "Repuestos", rubro: " FRENOS ", marca: "", proveedor: "Icepar", texto: "" };
  assert.deepEqual(cuerpoEstadoMasivo(filtro, { accion: "habilitar_venta" }), {
    accion: "habilitar_venta", dry_run: true, categoria: "Repuestos", rubro: "FRENOS", proveedor: "Icepar", estado: "activos",
  });
  assert.deepEqual(cuerpoEstadoMasivo(filtro, { accion: "ocultar", dryRun: false, motivo: "  sin stock " }), {
    accion: "ocultar", dry_run: false, categoria: "Repuestos", rubro: "FRENOS", proveedor: "Icepar", motivo: "sin stock",
  });
  assert.equal(cuerpoEstadoMasivo(filtro, { accion: "solo_consulta", estado: "todos" }).estado, "todos");
});

test("validaciones", () => {
  assert.equal(hayFiltro({ categoria: " " }), false);
  assert.match(validarEstadoMasivo({}, { accion: "ocultar" }), /al menos un filtro/);
  assert.match(validarEstadoMasivo({ categoria: "Repuestos" }, { accion: "x" }), /Elegí qué hacer/);
  assert.equal(validarEstadoMasivo({ categoria: "Repuestos" }, { accion: "ocultar" }), "");
  assert.match(validarEstadoMasivo({ categoria: "Repuestos" }, { accion: "ocultar", dryRun: false, motivo: "ok" }), /motivo/);
  assert.equal(validarEstadoMasivo({ categoria: "Repuestos" }, { accion: "ocultar", dryRun: false, motivo: "sin stock" }), "");
});

test("resumen y confirmación", () => {
  const previa = { accion: "habilitar_venta", dry_run: true, afectados: 3500, ya_estaban: 12, omitidos_solo_consulta: 4 };
  const texto = resumenEstadoMasivo(previa);
  assert.match(texto, /3\.500 productos se habilitan para la venta/);
  assert.match(texto, /12 ya estaban así/);
  assert.match(texto, /4 aceites\/neumáticos se saltean/);
  assert.match(resumenEstadoMasivo({ accion: "ocultar", dry_run: false, afectados: 9, modificados: 8 }), /^8 productos se ocultan/);
  assert.match(confirmacionEstadoMasivo(previa), /Habilitar para la venta: 3\.500 productos/);
});

test("el listado del panel filtra por rubro (subcategoría)", () => {
  assert.equal(FILTROS_ADMIN_VACIOS.subcategoria, "");
  const query = new URLSearchParams(rutaListadoAdmin({ categoria: "Repuestos", subcategoria: "FRENOS" }).split("?")[1]);
  assert.equal(query.get("subcategoria"), "FRENOS");
  assert.equal(new URLSearchParams(rutaListadoAdmin({}).split("?")[1]).get("subcategoria"), null);
});
