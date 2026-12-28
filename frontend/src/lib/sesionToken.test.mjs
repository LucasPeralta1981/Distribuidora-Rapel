import test from "node:test";
import assert from "node:assert/strict";
import { esSesionVencida, textoGlobito, tokenVencido, unidadesCarrito, vencimientoToken } from "./sesionToken.mjs";

const jwt = (datos) => `x.${Buffer.from(JSON.stringify(datos)).toString("base64url")}.y`;

test("lee el vencimiento del token", () => {
  assert.equal(vencimientoToken(jwt({ exp: 123 })), 123);
  assert.equal(vencimientoToken("basura"), null);
});

test("detecta tokens vencidos o ilegibles", () => {
  const ahora = Date.UTC(2026, 11, 28);
  assert.equal(tokenVencido(jwt({ exp: ahora / 1000 - 10 }), ahora), true);
  assert.equal(tokenVencido(jwt({ exp: ahora / 1000 + 3600 }), ahora), false);
  assert.equal(tokenVencido(jwt({ sub: "a" }), ahora), false);
  assert.equal(tokenVencido("no-es-jwt", ahora), true);
  assert.equal(tokenVencido(null, ahora), true);
});

test("solo un 401 autenticado de la API (fuera de /auth/) cierra la sesión", () => {
  const apiUrl = "https://api.ejemplo.com/";
  assert.equal(esSesionVencida({ status: 401, url: "https://api.ejemplo.com/productos/", apiUrl, conToken: true }), true);
  assert.equal(esSesionVencida({ status: 403, url: "https://api.ejemplo.com/productos/", apiUrl, conToken: true }), false);
  assert.equal(esSesionVencida({ status: 401, url: "https://api.ejemplo.com/auth/login", apiUrl, conToken: true }), false);
  assert.equal(esSesionVencida({ status: 401, url: "https://otro.com/x", apiUrl, conToken: true }), false);
  assert.equal(esSesionVencida({ status: 401, url: "https://api.ejemplo.com/productos/", apiUrl, conToken: false }), false);
});

test("cuenta las unidades del carrito y arma el globito", () => {
  assert.equal(unidadesCarrito({ items: [{ cantidad: 2 }, { cantidad: 3 }, { cantidad: 0 }, {}] }), 5);
  assert.equal(unidadesCarrito(null), 0);
  assert.equal(textoGlobito(0), "");
  assert.equal(textoGlobito(7), "7");
  assert.equal(textoGlobito(150), "99+");
});
