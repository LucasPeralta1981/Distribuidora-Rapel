import test from "node:test";
import assert from "node:assert/strict";
import {
  agruparPorProveedor,
  armarSugerenciaLocal,
  cuerpoOrdenes,
  elegirOferta,
  enlaceWhatsAppProveedor,
  faltanteSugerido,
  guardarMarcaLocal,
  leerMarcasLocales,
  renglonesEditables,
  rutaPedirAProveedor,
  SIN_PROVEEDOR,
  telefonoWhatsApp,
  textoOrden,
  tienePedidoAProveedor,
} from "./pedidoProveedor.mjs";

test("faltante sugerido según stock negativo y en camino", () => {
  assert.equal(faltanteSugerido(3, { stock: -2 }), 2);
  assert.equal(faltanteSugerido(1, { stock: -5 }), 1);
  assert.equal(faltanteSugerido(3, { stock: 4 }), 0);
  assert.equal(faltanteSugerido(3, { stock: -2 }, 2), 0);
  assert.equal(faltanteSugerido(3, null), 3);
  assert.equal(faltanteSugerido(2, { a_pedido: true }), 2);
});

test("elige la oferta más barata disponible", () => {
  const ofertas = [
    { oferta_id: "1", costo: 1000, disponibilidad: "DISPONIBLE" },
    { oferta_id: "2", costo: 800, disponibilidad: "SIN_STOCK" },
    { oferta_id: "3", costo: 900, stock: 0 },
  ];
  assert.equal(elegirOferta(ofertas).oferta_id, "1");
  assert.equal(elegirOferta(ofertas.slice(1)).oferta_id, "2");
  assert.equal(elegirOferta([]), null);
});

const proveedores = [
  { _id: "p1", empresa: "Impotools", telefono: "249 15 431-8727", contacto: "Juan" },
  { _id: "p2", empresa: "Ferretera Sur", telefono: "" },
];
const pedido = {
  _id: "ped1",
  estado: "PAGADO",
  items: [
    { codigo: "A1", nombre: "Amoladora", cantidad: 3 },
    { codigo: "B2", nombre: "Disco", cantidad: 1 },
    { codigo: "C3", nombre: "Taladro", cantidad: 1 },
  ],
};
const productos = {
  A1: { codigo: "A1", stock: -2, a_pedido: true },
  B2: { codigo: "B2", stock: 10 },
  C3: { codigo: "C3", stock: -1, proveedor: "Ferretera Sur", precio_costo: 900 },
};
const ofertas = {
  A1: [
    { _id: "o1", proveedor_id: "p1", sku_proveedor: "IMP-A1", costo: 1000, disponibilidad: "DISPONIBLE" },
    { _id: "o2", proveedor_id: "p2", sku_proveedor: "FS-A1", costo: 1100 },
    { _id: "o3", proveedor_id: "p2", sku_proveedor: "VIEJA", costo: 1, activo: false },
  ],
};

test("arma la sugerencia en el navegador (sin backend nuevo)", () => {
  const s = armarSugerenciaLocal(pedido, productos, ofertas, proveedores);
  const [a1, b2, c3] = s.renglones;
  assert.equal(a1.cantidad_sugerida, 2);
  assert.equal(a1.ofertas.length, 2);
  assert.equal(a1.oferta_elegida, "o1");
  assert.equal(a1.ofertas[0].proveedor_telefono, "249 15 431-8727");
  assert.equal(b2.necesita_pedir, false);
  assert.equal(c3.ofertas[0].desde_ficha, true);
  assert.equal(c3.ofertas[0].proveedor_id, "p2");
});

test("agrupa por proveedor, calcula subtotales y arma el cuerpo y el texto", () => {
  const renglones = renglonesEditables(armarSugerenciaLocal(pedido, productos, ofertas, proveedores));
  assert.deepEqual(renglones.map((r) => r.incluido), [true, false, true]);
  renglones[2].costo = null;
  renglones[0].nota = "urgente";
  const grupos = agruparPorProveedor(renglones);
  assert.equal(grupos.length, 2);
  assert.equal(grupos[0].proveedor, "Impotools");
  assert.equal(grupos[0].total, 2000);
  assert.equal(grupos[0].items[0].sku_proveedor, "IMP-A1");
  assert.equal(grupos[1].costos_incompletos, true);

  // Cambiar a la otra oferta lo pasa al otro proveedor.
  renglones[0].indice_oferta = 1;
  assert.equal(agruparPorProveedor(renglones).length, 1);
  renglones[0].indice_oferta = 0;

  const cuerpo = cuerpoOrdenes(grupos, "ped1", "Retiro el lunes");
  assert.equal(cuerpo.ordenes[0].pedido_id, "ped1");
  assert.equal(cuerpo.ordenes[0].proveedor_id, "p1");
  assert.equal(cuerpo.ordenes[0].items[0].costo_unitario, 1000);
  assert.equal("costo_unitario" in cuerpo.ordenes[1].items[0], false);

  const texto = textoOrden(grupos[0], { numero: "OC-00001", notaGeneral: "Retiro el lunes" });
  assert.match(texto, /Hola Juan/);
  assert.match(texto, /OC-00001/);
  assert.match(texto, /2 x IMP-A1 - Amoladora/);
  assert.match(texto, /\[urgente\]/);
  assert.match(texto, /Total estimado/);
  assert.match(texto, /Retiro el lunes/);
  assert.doesNotMatch(textoOrden(grupos[0], { conCostos: false }), /\$/);
});

test("sin proveedor asignado queda en un grupo aparte", () => {
  const renglones = [{ incluido: true, cantidad: 1, codigo: "Z", nombre: "Z", ofertas: [], indice_oferta: -1, costo: null }];
  assert.equal(agruparPorProveedor(renglones)[0].clave, SIN_PROVEEDOR);
  renglones[0].proveedor_manual = "Casa X";
  const [grupo] = agruparPorProveedor(renglones);
  assert.equal(grupo.proveedor, "Casa X");
  assert.equal(cuerpoOrdenes([grupo], "").ordenes[0].proveedor, "Casa X");
});

test("teléfonos argentinos para WhatsApp", () => {
  assert.equal(telefonoWhatsApp("249 15 431-8727"), "5492494318727");
  assert.equal(telefonoWhatsApp("+54 9 249 431-8727"), "5492494318727");
  assert.equal(telefonoWhatsApp("0249 4318727"), "5492494318727");
  assert.equal(telefonoWhatsApp("011 15 1234-5678"), "5491112345678");
  assert.equal(telefonoWhatsApp("123"), "");
  assert.equal(enlaceWhatsAppProveedor("", "hola mundo"), "https://wa.me/?text=hola%20mundo");
  assert.equal(enlaceWhatsAppProveedor("2494318727", "x"), "https://wa.me/5492494318727?text=x");
});

test("marca 'Pedido a proveedor' del servidor o local", () => {
  const almacen = { datos: {}, getItem(k) { return this.datos[k] ?? null; }, setItem(k, v) { this.datos[k] = v; } };
  assert.deepEqual(leerMarcasLocales(almacen), {});
  guardarMarcaLocal(almacen, "ped1", ["Impotools"]);
  const marcas = leerMarcasLocales(almacen);
  assert.equal(tienePedidoAProveedor({ _id: "ped1" }, marcas), true);
  assert.equal(tienePedidoAProveedor({ _id: "ped2" }, marcas), false);
  assert.equal(tienePedidoAProveedor({ _id: "ped2", ordenes_compra: [{ numero: "OC-1" }] }), true);
  assert.equal(tienePedidoAProveedor({ _id: "ped3", pedido_a_proveedor: true }), true);
  almacen.setItem("rapel_pedidos_a_proveedor", "{roto");
  assert.deepEqual(leerMarcasLocales(almacen), {});
  assert.equal(rutaPedirAProveedor("a b"), "/admin/pedidos/proveedor?pedido=a%20b");
});
