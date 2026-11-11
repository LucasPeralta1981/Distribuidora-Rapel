import assert from "node:assert/strict";
import test from "node:test";
import { filtrarProductos } from "./catalogo.mjs";

test("busca productos sin distinguir mayúsculas ni tildes", () => {
  const productos = [
    { codigo: "B-01", nombre: "Bujía Iridium", stock: 4 },
    { codigo: "A-01", nombre: "Aceite de motor", stock: 8 },
  ];

  const resultado = filtrarProductos(productos, { busqueda: "bujia" });

  assert.deepEqual(resultado.map((producto) => producto.codigo), ["B-01"]);
});

test("combina categoría y stock, ordena por precio y conserva la lista original", () => {
  const productos = [
    { codigo: "N-02", nombre: "Neumático mediano", categoria: "Neumáticos", stock: 3, precio: 180 },
    { codigo: "N-01", nombre: "Neumático chico", categoria: "Neumáticos", stock: 2, precio: 90 },
    { codigo: "N-03", nombre: "Neumático grande", categoria: "Neumáticos", stock: 0, precio: 50 },
    { codigo: "A-01", nombre: "Aceite", categoria: "Lubricantes", stock: 5, precio: 70 },
  ];
  const ordenOriginal = productos.map((producto) => producto.codigo);

  const resultado = filtrarProductos(productos, {
    categoria: "Neumáticos",
    soloConStock: true,
    orden: "precio-asc",
  });

  assert.deepEqual(resultado.map((producto) => producto.codigo), ["N-01", "N-02"]);
  assert.deepEqual(productos.map((producto) => producto.codigo), ordenOriginal);
});
