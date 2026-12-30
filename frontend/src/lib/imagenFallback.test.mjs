import assert from "node:assert/strict";
import test from "node:test";
import { existsSync } from "node:fs";
import { IMAGEN_SIN_FOTO, codificarEspacios, etiquetaRubro, rubroGenerico, srcImagenProducto, usaImagenSinFoto } from "./imagenFallback.mjs";

test("sin imagen o valores basura usan la imagen R.A.P.E.L", () => {
  for (const valor of [undefined, null, "", "   ", "string", "String", "null", "undefined", "-", "sin imagen", 123, {}, "foto.jpg", "ftp://x.com/a.jpg", "javascript:alert(1)", "https://", "http://sin espacio.com/a b.jpg"]) {
    assert.equal(srcImagenProducto(valor), IMAGEN_SIN_FOTO, String(valor));
  }
  assert.equal(usaImagenSinFoto(""), true);
});

test("las fotos válidas se respetan", () => {
  assert.equal(srcImagenProducto("https://res.cloudinary.com/x/image/upload/a.webp"), "https://res.cloudinary.com/x/image/upload/a.webp");
  assert.equal(srcImagenProducto("  http://cdn.ejemplo.com/p/1.jpg "), "http://cdn.ejemplo.com/p/1.jpg");
  assert.equal(srcImagenProducto("/categorias/neumaticos.webp"), "/categorias/neumaticos.webp");
  assert.equal(srcImagenProducto("//cdn.ejemplo.com/a.png"), "https://cdn.ejemplo.com/a.png");
  assert.equal(usaImagenSinFoto("https://cdn.ejemplo.com/a.png"), false);
});

test("nunca el logo de Icepar ni placeholders ajenos", () => {
  assert.equal(srcImagenProducto("https://www.icepar.com.ar/img/logo-icepar.png"), IMAGEN_SIN_FOTO);
  assert.equal(srcImagenProducto("https://proveedor.com/img/no-image.jpg"), IMAGEN_SIN_FOTO);
  assert.equal(srcImagenProducto("https://proveedor.com/placeholder.png"), IMAGEN_SIN_FOTO);
  assert.equal(srcImagenProducto(IMAGEN_SIN_FOTO), IMAGEN_SIN_FOTO);
});

test("el archivo de la imagen de reemplazo existe en public/", () => {
  assert.ok(existsSync(new URL("../../public" + IMAGEN_SIN_FOTO, import.meta.url)));
});

test("URLs con espacios o acentos se codifican (fotos de Impotools)", () => {
  assert.equal(
    srcImagenProducto("https://www.impotools.com.ar/gestion/ufiles/20261/f20263-3--Cinta 2.jpg"),
    "https://www.impotools.com.ar/gestion/ufiles/20261/f20263-3--Cinta%202.jpg"
  );
  assert.equal(codificarEspacios("https://x.com/Catálogo Work.jpg"), "https://x.com/Cat%C3%A1logo%20Work.jpg");
  // no se codifica dos veces
  assert.equal(codificarEspacios("https://x.com/a%20b(1).jpg"), "https://x.com/a%20b(1).jpg");
  assert.equal(srcImagenProducto("https://www.icepar.com.ar/storage/productos/FI-547.jpg"), "https://www.icepar.com.ar/storage/productos/FI-547.jpg");
});

test("imagen genérica por rubro según categoría y nombre", () => {
  assert.equal(rubroGenerico({ categoria: "Herramientas", nombre: "Amoladora" }), "herramientas");
  assert.equal(rubroGenerico({ categoria: "Neumáticos" }), "neumaticos");
  assert.equal(rubroGenerico({ categoria: "Urea AdBlue" }), "urea");
  assert.equal(rubroGenerico({ categoria: "Calzado de seguridad" }), "calzado");
  assert.equal(rubroGenerico({ categoria: "Repuestos", nombre: "AMORT D VW AMAROK 09->" }), "amortiguador");
  assert.equal(rubroGenerico({ categoria: "Repuestos", nombre: "FILTRO AIRE CHEVROLET Astra" }), "filtro");
  assert.equal(rubroGenerico({ categoria: "Repuestos", nombre: "KIT DISTRI K025310XS CORSA" }), "correa");
  assert.equal(rubroGenerico({ categoria: "Repuestos", nombre: "EXTREMO DER AUDI A1" }), "suspension");
  assert.equal(rubroGenerico({ categoria: "Repuestos", nombre: "Regulador tipo Delco Remy 14,8V" }), "electrico");
  assert.equal(rubroGenerico({ categoria: "Repuestos", nombre: "Corsa (Diesel) 1,7" }), "repuestos");
  assert.equal(rubroGenerico({}), "generico");
  assert.equal(etiquetaRubro("freno"), "Frenos");
  assert.equal(etiquetaRubro("xx", "Otra"), "Otra");
});

test("reintentos: URL con parámetro anti-caché y Referer sólo en el último intento", async () => {
  const { urlConReintento, referrerDeIntento, imagenRota, REINTENTOS_IMAGEN, ESPERA_REINTENTO_MS } = await import("./imagenFallback.mjs");
  const u = "https://www.impotools.com.ar/gestion/ufiles/20262/f20267-6--Voran.jpg";
  assert.equal(urlConReintento(u, 0), u);
  assert.equal(urlConReintento(u, 1), u + "?rapel_r=1");
  assert.equal(urlConReintento(u + "?v=3", 2), u + "?v=3&rapel_r=2");
  assert.equal(urlConReintento(u + "#x", 1), u + "?rapel_r=1#x");
  assert.equal(urlConReintento("data:image/png;base64,AAAA", 1), "data:image/png;base64,AAAA");
  assert.equal(urlConReintento(IMAGEN_SIN_FOTO, 1), IMAGEN_SIN_FOTO);
  assert.equal(REINTENTOS_IMAGEN, 2);
  assert.equal(ESPERA_REINTENTO_MS.length, REINTENTOS_IMAGEN + 1);
  assert.equal(referrerDeIntento(0), "no-referrer");
  assert.equal(referrerDeIntento(1), "no-referrer");
  assert.equal(referrerDeIntento(2), "strict-origin-when-cross-origin");
  assert.equal(imagenRota({ complete: true, naturalWidth: 0 }), true);
  assert.equal(imagenRota({ complete: true, naturalWidth: 1200 }), false);
  assert.equal(imagenRota({ complete: false, naturalWidth: 0 }), false); // todavía cargando o lazy
  assert.equal(imagenRota(null), false);
});

test("la foto de Calzado de seguridad (Voran) es válida y no usa la genérica", () => {
  const u = "https://www.impotools.com.ar/gestion/ufiles/20262/f20267-6--Voran.jpg";
  assert.equal(srcImagenProducto(u), u);
  assert.equal(usaImagenSinFoto(u), false);
});
