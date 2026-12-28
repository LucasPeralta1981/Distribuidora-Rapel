import assert from "node:assert/strict";
import test from "node:test";
import {
  calcularPrecio,
  coeficienteDesdePorcentaje,
  enlaceWhatsAppA,
  formatearPrecio,
  idYoutube,
  normalizarConfiguracion,
} from "./tienda.mjs";
import { codigoVisible, estaDisponible, filtrarProductos, marcaVisible } from "./catalogo.mjs";

test("arma el enlace de WhatsApp con el mensaje prellenado", () => {
  assert.equal(
    enlaceWhatsAppA("+54 9 249 431-8727", "Hola, quiero hacer una consulta"),
    "https://wa.me/5492494318727?text=Hola%2C%20quiero%20hacer%20una%20consulta"
  );
  assert.equal(enlaceWhatsAppA(""), "https://wa.me/5492494318727");
});

test("configuración: un backend viejo (sin datos) deja el botón activo con el número por defecto", () => {
  assert.deepEqual(normalizarConfiguracion(null), {
    whatsapp_activo: true,
    whatsapp_numero: "5492494318727",
    whatsapp_mensaje: "Hola, quiero hacer una consulta",
  });
  const apagado = normalizarConfiguracion({ whatsapp_activo: false, whatsapp_numero: "12", whatsapp_mensaje: " " });
  assert.equal(apagado.whatsapp_activo, false);
  assert.equal(apagado.whatsapp_numero, "5492494318727");
});

test("extrae el id de distintos enlaces de YouTube", () => {
  for (const url of [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://youtu.be/dQw4w9WgXcQ?si=x",
    "https://www.youtube.com/shorts/dQw4w9WgXcQ",
    "dQw4w9WgXcQ",
  ]) {
    assert.equal(idYoutube(url), "dQw4w9WgXcQ");
  }
  assert.equal(idYoutube("https://vimeo.com/1"), "");
});

test("precio = base × coeficiente con redondeo", () => {
  assert.equal(calcularPrecio(1000, 1.25), 1250);
  assert.equal(calcularPrecio(1234, 1, "10"), 1230);
  assert.equal(calcularPrecio(1000.555, 1, "centavos"), 1000.56);
  assert.equal(coeficienteDesdePorcentaje(35), 1.35);
  assert.equal(formatearPrecio(10783), "$\u00a010.783");
  assert.equal(formatearPrecio(null), "");
});

test("marca y código visibles", () => {
  assert.equal(marcaVisible({ marca: "", proveedor: "Impotools", codigo: "EMYH1350" }), "EMTOP");
  assert.equal(marcaVisible({ marca: "", proveedor: "Impotools", codigo: "25001" }), "");
  assert.equal(marcaVisible({ marca: "Shell" }), "Shell");
  assert.equal(codigoVisible({ codigo: "L60703", sku: "" }), "L60703");
  assert.equal(codigoVisible({ codigo: "X", sku: "SKU-1" }), "SKU-1");
});

test("los artículos a pedido cuentan como disponibles; los de consulta no", () => {
  assert.equal(estaDisponible({ stock: 0, a_pedido: true }), true);
  assert.equal(estaDisponible({ stock: 0, a_pedido: true, venta_habilitada: false }), false);
  const productos = [
    { codigo: "EMYH1", nombre: "Llave", marca: "", proveedor: "Impotools", stock: 0, a_pedido: true },
    { codigo: "L1", nombre: "Aceite", marca: "Shell", stock: 0, venta_habilitada: false },
  ];
  assert.deepEqual(filtrarProductos(productos, { busqueda: "emtop" }).map((p) => p.codigo), ["EMYH1"]);
  assert.deepEqual(filtrarProductos(productos, { soloConStock: true }).map((p) => p.codigo), ["EMYH1"]);
});

test("precio de productos solo consulta: sólo el ADMIN lo ve", async () => {
  const { esRolAdmin, precioSoloAdmin, precioDeRespuestaAdmin, ETIQUETA_PRECIO_ADMIN } = await import("./tienda.mjs");
  const aceite = { codigo: "L62563", venta_habilitada: false, solo_consulta: true, precio: 15230.5 };
  const sinPrecioPublico = { codigo: "L62563", venta_habilitada: false, solo_consulta: true };
  const comun = { codigo: "A1", venta_habilitada: true, precio: 1000 };

  assert.equal(esRolAdmin("admin"), true);
  assert.equal(esRolAdmin("CLIENTE"), false);
  assert.equal(esRolAdmin(""), false);

  assert.equal(precioSoloAdmin(aceite, true), 15230.5);
  assert.equal(precioSoloAdmin(aceite, false), null, "nunca para clientes o visitantes");
  assert.equal(precioSoloAdmin(comun, true), null, "el vendible ya muestra su precio normal");
  assert.equal(precioSoloAdmin(sinPrecioPublico, true), null);
  assert.equal(precioSoloAdmin(sinPrecioPublico, true, 9900), 9900, "respaldo del listado del panel");
  assert.equal(precioSoloAdmin(sinPrecioPublico, false, 9900), null);
  assert.equal(precioSoloAdmin({ ...aceite, precio: 0 }, true), null);
  assert.equal(precioSoloAdmin({ codigo: "X", solo_consulta: true, precio: "abc" }, true), null);

  const respuesta = { items: [{ codigo: "L625630", precio: 1 }, { codigo: "l62563", precio: 777 }] };
  assert.equal(precioDeRespuestaAdmin(respuesta, "L62563"), 777);
  assert.equal(precioDeRespuestaAdmin([{ codigo: "Z", sku: "SK-1", precio: 5 }], "sk-1"), 5);
  assert.equal(precioDeRespuestaAdmin({ items: [] }, "L62563"), null);
  assert.match(ETIQUETA_PRECIO_ADMIN, /sólo vos lo ves/);
});
