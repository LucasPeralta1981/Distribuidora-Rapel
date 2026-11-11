import unittest
import os
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("MONGO_URI", "mongodb://127.0.0.1:27017/rapel_test")
os.environ.setdefault("JWT_SECRET", "test-secret")

from bson import ObjectId

from models.crear_pedido import CrearPedido
from routes import carrito as carrito_routes
from routes import pedidos as pedido_routes
from routes import productos as productos_routes
from services import excel_service, precio_service


def fake_db():
    return SimpleNamespace(
        productos=Mock(),
        carritos=Mock(),
        pedidos=Mock(),
        envios=Mock(),
        cupones=Mock(),
        pagos=Mock(),
        clientes=Mock(),
        facturas=Mock(),
        configuracion=Mock(),
        proveedores=Mock(),
    )


class WholesalePriceTests(unittest.TestCase):
    def test_admin_can_set_or_clear_a_product_wholesale_price(self):
        database = fake_db()
        database.productos.update_one.return_value = SimpleNamespace(matched_count=1)
        admin = {"email": "admin@example.com", "rol": "ADMIN", "tipo": "B2B"}

        with patch.object(productos_routes, "db", database):
            result = productos_routes.actualizar_precio_mayorista(
                "A1", productos_routes.PrecioMayoristaActualizado(precio_mayorista=75), admin
            )
            productos_routes.actualizar_precio_mayorista(
                "A1", productos_routes.PrecioMayoristaActualizado(precio_mayorista=None), admin
            )

        self.assertEqual(result["precio_mayorista"], 75)
        self.assertEqual(database.productos.update_one.call_count, 2)

    def test_catalog_prices_are_role_aware_and_do_not_leak(self):
        producto = {
            "_id": ObjectId(),
            "codigo": "A1",
            "precio": 100,
            "precio_mayorista": 75,
        }

        minorista = precio_service.producto_para_usuario(
            producto, {"rol": "CLIENTE", "tipo": "B2C"}
        )
        mayorista = precio_service.producto_para_usuario(
            producto, {"rol": "CLIENTE", "tipo": "B2B"}
        )
        administrador = precio_service.producto_para_usuario(
            producto, {"rol": "ADMIN", "tipo": "B2B"}
        )

        self.assertEqual(minorista["precio"], 100)
        self.assertEqual(minorista["precio_tipo"], "MINORISTA")
        self.assertNotIn("precio_mayorista", minorista)
        self.assertEqual(mayorista["precio"], 75)
        self.assertEqual(mayorista["precio_tipo"], "MAYORISTA")
        self.assertNotIn("precio_mayorista", mayorista)
        self.assertEqual(administrador["precio"], 100)
        self.assertEqual(administrador["precio_mayorista"], 75)

    def test_b2b_cart_uses_product_wholesale_price(self):
        database = fake_db()
        database.carritos.find_one.return_value = None
        database.productos.find_one.return_value = {
            "codigo": "A1", "sku": "SKU-A1", "nombre": "Producto",
            "precio": 100, "precio_mayorista": 75,
        }
        data = carrito_routes.AgregarCarrito(
            cliente_email="buyer@example.com", codigo_producto="A1", cantidad=2
        )
        usuario = {"email": "buyer@example.com", "rol": "CLIENTE", "tipo": "B2B"}

        with patch.object(carrito_routes, "db", database), patch.object(
            carrito_routes, "validar_stock", return_value=True
        ):
            resultado = carrito_routes.agregar_producto(data, usuario)

        guardado = database.carritos.insert_one.call_args.args[0]
        self.assertTrue(resultado["ok"])
        self.assertEqual(guardado["items"][0]["precio"], 75)
        self.assertEqual(guardado["items"][0]["subtotal"], 150)

    def test_b2b_checkout_recalculates_wholesale_price_on_server(self):
        database = fake_db()
        carrito_id = ObjectId()
        database.carritos.find_one.return_value = {
            "_id": carrito_id, "items": [{"codigo": "A1", "cantidad": 2}],
        }
        database.carritos.update_one.return_value = SimpleNamespace(modified_count=1)
        database.productos.find_one.return_value = {
            "codigo": "A1", "sku": "SKU-A1", "nombre": "Producto",
            "precio": 100, "precio_mayorista": 75,
        }
        database.pedidos.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        usuario = {"email": "buyer@example.com", "rol": "CLIENTE", "tipo": "B2B"}

        with patch.object(pedido_routes, "db", database), patch.object(
            pedido_routes, "descontar_stock", return_value=True
        ):
            resultado = pedido_routes.crear_desde_carrito(
                CrearPedido(cliente_email="buyer@example.com"), usuario
            )

        pedido = database.pedidos.insert_one.call_args.args[0]
        self.assertEqual(pedido["items"][0]["precio"], 75)
        self.assertEqual(pedido["subtotal"], 150)
        self.assertEqual(pedido["iva"], 31.5)
        self.assertEqual(pedido["total"], 181.5)
        self.assertEqual(resultado["total"], 181.5)

    def test_csv_import_accepts_optional_wholesale_price(self):
        contenido = (
            "codigo,nombre,categoria,precio,precio_mayorista,stock\n"
            "A1,Producto,Herramientas,100,75,2\n"
        ).encode("utf-8")
        database = fake_db()
        database.productos.find.return_value = []

        with patch.object(excel_service, "db", database):
            resultado = excel_service.previsualizar_productos_excel(contenido, "productos.csv")

        self.assertEqual(resultado["errores"], [])
        self.assertEqual(resultado["productos"][0]["producto"]["precio_mayorista"], 75)


if __name__ == "__main__":
    unittest.main()
