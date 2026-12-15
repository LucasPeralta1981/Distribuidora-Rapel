from services.precio_service import producto_para_usuario
from models.producto import Producto


def _p(**kw):
    base = {"_id": "x", "codigo": "L60703", "nombre": "HELIX HX3 20W-50 X 1 LT",
            "precio": 10300, "precio_mayorista": 9000, "stock": 0,
            "venta_habilitada": False}
    base.update(kw)
    return base


def test_publico_no_ve_precio_en_solo_consulta():
    r = producto_para_usuario(_p())
    assert "precio" not in r and "precio_mayorista" not in r
    assert r["solo_consulta"] is True


def test_admin_ve_precio_en_solo_consulta():
    r = producto_para_usuario(_p(), {"rol": "ADMIN"})
    assert r["precio"] == 10300


def test_venta_habilitada_muestra_precio():
    r = producto_para_usuario(_p(venta_habilitada=True))
    assert r["precio"] == 10300 and "solo_consulta" not in r


def test_modelo_por_defecto_vende():
    assert Producto.model_fields["venta_habilitada"].default is True
