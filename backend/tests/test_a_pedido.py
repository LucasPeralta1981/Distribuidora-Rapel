from unittest.mock import MagicMock

import services.stock_service as stock


def _db(producto):
    db = MagicMock()
    db.productos.find_one.return_value = producto
    return db


def test_a_pedido_valida_sin_stock(monkeypatch):
    monkeypatch.setattr(stock, "db", _db({"codigo": "X", "stock": 0, "a_pedido": True}))
    assert stock.validar_stock("X", 50) is True
    assert stock.verificar_stock_pedido([{"codigo": "X", "cantidad": 50}]) is True


def test_a_pedido_no_descuenta_ni_suma(monkeypatch):
    db = _db({"codigo": "X", "stock": 0, "a_pedido": True})
    monkeypatch.setattr(stock, "db", db)
    assert stock.descontar_stock("X", 3) is True
    assert stock.aumentar_stock("X", 3) is True
    db.productos.update_one.assert_not_called()


def test_sin_a_pedido_respeta_stock(monkeypatch):
    monkeypatch.setattr(stock, "db", _db({"codigo": "X", "stock": 2}))
    assert stock.validar_stock("X", 3) is False
    assert stock.validar_stock("X", 2) is True
