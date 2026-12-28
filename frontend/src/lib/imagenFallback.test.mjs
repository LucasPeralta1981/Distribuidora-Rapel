import assert from "node:assert/strict";
import test from "node:test";
import { existsSync } from "node:fs";
import { IMAGEN_SIN_FOTO, srcImagenProducto, usaImagenSinFoto } from "./imagenFallback.mjs";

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
