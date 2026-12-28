from types import SimpleNamespace
from unittest.mock import MagicMock

import services.stock_service as stock
from services.precio_service import producto_para_usuario


def _db(producto):
    db = MagicMock()
    db.productos.find_one.return_value = producto
    db.productos.update_one.return_value = SimpleNamespace(matched_count=1, modified_count=1)
    return db


def test_a_pedido_valida_sin_stock(monkeypatch):
    monkeypatch.setattr(stock, "db", _db({"codigo": "X", "stock": 0, "a_pedido": True}))
    assert stock.validar_stock("X", 50) is True
    assert stock.verificar_stock_pedido([{"codigo": "X", "cantidad": 50}]) is True


def test_a_pedido_descuenta_aunque_quede_negativo(monkeypatch):
    db = _db({"codigo": "X", "stock": 0, "a_pedido": True})
    monkeypatch.setattr(stock, "db", db)
    assert stock.descontar_stock("X", 3) is True
    assert db.productos.update_one.call_args.args == ({"codigo": "X"}, {"$inc": {"stock": -3}})
    assert stock.aumentar_stock("X", 3) is True
    assert db.productos.update_one.call_args.args == ({"codigo": "X"}, {"$inc": {"stock": 3}})


def test_sin_a_pedido_respeta_stock(monkeypatch):
    monkeypatch.setattr(stock, "db", _db({"codigo": "X", "stock": 2}))
    assert stock.validar_stock("X", 3) is False
    assert stock.validar_stock("X", 2) is True


def test_cliente_no_ve_stock_negativo():
    producto = {"codigo": "X", "precio": 100, "stock": -4, "a_pedido": True}
    assert producto_para_usuario(producto, None)["stock"] == 0
    assert producto_para_usuario(producto, {"rol": "ADMIN"})["stock"] == -4


def test_compra_proveedor_suma_stock(monkeypatch):
    import routes.compras as compras
    db = MagicMock()
    db.productos.find.return_value = [{"codigo": "X", "nombre": "Llave", "stock": -2}]
    db.compras_proveedor.insert_one.return_value = SimpleNamespace(inserted_id="abc")
    monkeypatch.setattr(compras, "db", db)
    resultado = compras.registrar_compra(compras.CrearCompra(
        proveedor="Impotools", items=[{"codigo": "X", "cantidad": 5, "costo_unitario": 10}]
    ))
    db.productos.update_one.assert_called_once_with({"codigo": "X"}, {"$inc": {"stock": 5}})
    assert resultado["total"] == 50


def test_registrar_pago_manual_aprueba_y_factura(monkeypatch):
    import routes.admin as admin
    db = MagicMock()
    db.pedidos.find_one.return_value = {"_id": "1", "estado": "PENDIENTE", "estado_pago": "PENDIENTE"}
    monkeypatch.setattr(admin, "db", db)
    monkeypatch.setattr(admin, "crear_factura", lambda pedido_id: {"numero": 7})
    r = admin.registrar_pago_manual("6b20447059e1320857e02f20", admin.RegistrarPago(medio="transferencia", nota="Transferencia recibida"))
    assert r["numero_factura"] == 7
    assert db.pedidos.update_one.call_args.args[1]["$set"]["estado_pago"] == "APROBADO"
