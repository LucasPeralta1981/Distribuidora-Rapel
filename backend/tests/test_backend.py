"""Pruebas de regresión aisladas para los flujos críticos del backend.

Se usan unittest y dobles en memoria. Las variables de entorno se reemplazan
antes de importar la aplicación para evitar conexiones a servicios reales.
"""

import asyncio
import hashlib
import hmac
import importlib
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import urlsplit


BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ["MONGO_URI"] = (
    "mongodb://127.0.0.1:27017/?connectTimeoutMS=100&serverSelectionTimeoutMS=100"
)
os.environ["MONGO_DB_NAME"] = "rapel_test_unit"
os.environ["JWT_SECRET"] = "backend-tests-only-jwt-secret"
os.environ["MERCADOPAGO_ACCESS_TOKEN"] = "TEST-0000000000000000"
os.environ["MERCADOPAGO_WEBHOOK_SECRET"] = "backend-tests-only-webhook-secret"
os.environ["BACKEND_PUBLIC_URL"] = "https://backend.test.invalid"
os.environ["FRONTEND_PUBLIC_URL"] = "https://frontend.test.invalid"

from bson import ObjectId
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from starlette.requests import Request

import main
import routes.auth as auth_routes
import routes.carrito as carrito_routes
import routes.clientes as clientes_routes
import routes.envios as envios_routes
import routes.proveedores as proveedores_routes
import routes.facturas as factura_routes
import routes.pedidos as pedido_routes
import routes.productos as producto_routes
import routes.webhook as webhook_routes
import routes.ofertas as ofertas_routes
import services.cupon_service as cupon_service
import services.cloudinary_service as cloudinary_service
import services.excel_service as excel_service
import services.email_service as email_service
import services.factura_service as factura_service
import services.jwt_service as jwt_service
import services.mercadopago_service as mercadopago_service
import services.pago_service as pago_service
import services.password_service as password_service
import services.pedido_service as pedido_service
import services.security_service as security_service
import services.stock_service as stock_service
from models.carrito import AgregarCarrito
from models.cliente import Cliente
from models.crear_pedido import CrearPedido
from models.producto import Producto
from models.usuarios_admin import CrearAdministradorInicial, UsuarioAdministrado
from models.proveedor import CrearProveedor


def fake_db(**collections):
    names = {
        "clientes", "pedidos", "pagos", "facturas", "contadores",
        "productos", "carritos", "alertas", "cupones", "categorias",
        "configuracion", "proveedores", "envios", "ofertas", "videos",
    }
    result = {name: Mock(name=f"{name}_collection") for name in names}
    result.update(collections)
    return SimpleNamespace(**result)


def make_signature(data_id, request_id, timestamp="1760000000"):
    manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{timestamp};"
    digest = hmac.new(
        os.environ["MERCADOPAGO_WEBHOOK_SECRET"].encode(),
        manifest.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"ts={timestamp},v1={digest}"


def make_request(method, path, body=None, headers=None):
    parsed = urlsplit(path)
    raw_body = b"" if body is None else json.dumps(body).encode("utf-8")
    request_headers = [(b"host", b"testserver")]
    if body is not None:
        request_headers.extend([
            (b"content-type", b"application/json"),
            (b"content-length", str(len(raw_body)).encode()),
        ])
    for name, value in (headers or {}).items():
        request_headers.append((name.lower().encode(), value.encode()))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": parsed.path,
        "raw_path": parsed.path.encode(),
        "query_string": parsed.query.encode(),
        "root_path": "",
        "headers": request_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    delivered = False

    async def receive():
        nonlocal delivered
        if not delivered:
            delivered = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    return Request(scope, receive)


def run_app_request(request):
    sent = []

    async def send(message):
        sent.append(message)

    async def invoke():
        await main.app(request.scope, request.receive, send)

    asyncio.run(invoke())
    start = next(message for message in sent if message["type"] == "http.response.start")
    body = b"".join(
        message.get("body", b"")
        for message in sent
        if message["type"] == "http.response.body"
    )
    return start["status"], body


class ApiWiringTests(unittest.TestCase):
    def test_application_imports_and_registers_routes(self):
        self.assertEqual(main.app.title, "Rapel Ecommerce API")
        paths = main.app.openapi()["paths"]
        self.assertGreaterEqual(len(paths), 35)
        self.assertIn("/webhook/", paths)
        self.assertIn("/facturas/generar/{pedido_id}", paths)
        self.assertIn("/auth/inicializar-admin", paths)
        self.assertIn("/clientes/", paths)
        self.assertIn("/proveedores/", paths)
        self.assertIn("/envios/tarifa", paths)
        self.assertIn("/ofertas/", paths)
        self.assertIn("/ofertas/{oferta_id}/imagen", paths)

    def test_backend_sources_compile_and_service_modules_import(self):
        excluded = {"venv", "__pycache__", ".git"}
        source_files = [
            path for path in BACKEND_ROOT.rglob("*.py")
            if not any(part in excluded for part in path.parts)
        ]
        self.assertGreaterEqual(len(source_files), 35)
        for path in source_files:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        for module_name in (
            "services.cloudinary_service", "services.email_service",
            "services.whatsapp_service", "services.excel_service",
        ):
            importlib.import_module(module_name)

    def test_cloudinary_wrapper_returns_uploaded_url(self):
        with patch.object(
            cloudinary_service.cloudinary.uploader,
            "upload",
            return_value={"secure_url": "https://images.example.test/a1.png"},
        ) as upload:
            url = cloudinary_service.subir_imagen(b"test-image")
        self.assertEqual(url, "https://images.example.test/a1.png")
        upload.assert_called_once_with(b"test-image")

    def test_root_endpoint_responds_through_asgi(self):
        status, body = run_app_request(make_request("GET", "/"))
        self.assertEqual(status, 200)
        self.assertIn("API RAPEL funcionando", body.decode())


class AuthenticationTests(unittest.TestCase):
    def test_first_admin_requires_configured_secret_and_forces_admin_role(self):
        database = fake_db()
        database.clientes.find_one.side_effect = [None, None]
        database.configuracion.find_one_and_update.return_value = None
        database.clientes.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        datos = CrearAdministradorInicial(
            nombre="Administradora", email="ADMIN@example.com", telefono="123456789",
            password="una-clave-segura-de-12", token="t" * 32,
        )
        with patch.object(auth_routes, "db", database), patch.object(
            auth_routes, "hash_password", return_value="hashed-admin"
        ), patch.dict(os.environ, {"ADMIN_BOOTSTRAP_TOKEN": "t" * 32}):
            resultado = auth_routes.inicializar_admin(datos)
        guardado = database.clientes.insert_one.call_args.args[0]
        self.assertTrue(resultado["ok"])
        self.assertEqual(guardado["email"], "admin@example.com")
        self.assertEqual(guardado["rol"], "ADMIN")
        self.assertEqual(guardado["tipo"], "B2B")
        self.assertEqual(guardado["password"], "hashed-admin")

    def test_first_admin_setup_rejects_wrong_token_without_database_write(self):
        database = fake_db()
        datos = CrearAdministradorInicial(
            nombre="Administradora", email="admin@example.com", telefono="123456789",
            password="una-clave-segura-de-12", token="x" * 32,
        )
        with patch.object(auth_routes, "db", database), patch.dict(
            os.environ, {"ADMIN_BOOTSTRAP_TOKEN": "t" * 32}
        ):
            with self.assertRaises(HTTPException) as rejected:
                auth_routes.inicializar_admin(datos)
        self.assertEqual(rejected.exception.status_code, 403)
        database.clientes.insert_one.assert_not_called()

    def test_admin_created_customer_is_forced_to_customer_and_must_rotate_password(self):
        database = fake_db()
        database.clientes.find_one.return_value = None
        database.clientes.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        datos = UsuarioAdministrado(
            nombre="Cliente nuevo", email="CLIENTE@example.com", telefono="123456789",
            password="clave-temporal-segura",
        )
        with patch.object(clientes_routes, "db", database), patch.object(
            clientes_routes, "hash_password", return_value="hashed-temporary"
        ):
            resultado = clientes_routes.crear_cliente(datos)
        guardado = database.clientes.insert_one.call_args.args[0]
        self.assertTrue(resultado["debe_cambiar_password"])
        self.assertEqual(guardado["email"], "cliente@example.com")
        self.assertEqual(guardado["rol"], "CLIENTE")
        self.assertEqual(guardado["tipo"], "B2C")
        self.assertTrue(guardado["debe_cambiar_password"])
        self.assertEqual(guardado["password"], "hashed-temporary")

    def test_admin_can_create_b2b_customer_with_valid_cuit_and_address(self):
        database = fake_db()
        database.clientes.find_one.return_value = None
        database.clientes.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        datos = UsuarioAdministrado(
            tipo="b2b",
            nombre="Contacto Empresa",
            email="COMPRAS@EMPRESA.COM",
            telefono="123456789",
            password="clave-temporal-segura",
            empresa="Empresa de prueba",
            cuit="20-12345678-6",
            direccion="Calle 123",
            localidad="Tandil",
            provincia="Buenos Aires",
        )
        with patch.object(clientes_routes, "db", database), patch.object(
            clientes_routes, "hash_password", return_value="hashed-temporary"
        ):
            resultado = clientes_routes.crear_cliente(datos)

        guardado = database.clientes.insert_one.call_args.args[0]
        self.assertEqual(resultado["tipo"], "B2B")
        self.assertEqual(guardado["rol"], "CLIENTE")
        self.assertEqual(guardado["tipo"], "B2B")
        self.assertEqual(guardado["empresa"], "Empresa de prueba")
        self.assertEqual(guardado["cuit"], "20-12345678-6")
        self.assertEqual(guardado["direccion"], "Calle 123")
        self.assertEqual(guardado["lista_precio"], "MAYORISTA")
        self.assertTrue(guardado["debe_cambiar_password"])

    def test_b2b_customer_requires_company_cuit_and_address(self):
        with self.assertRaises(ValidationError):
            UsuarioAdministrado(
                tipo="B2B",
                nombre="Contacto Empresa",
                email="compras@empresa.com",
                telefono="123456789",
                password="clave-temporal-segura",
                empresa="Empresa de prueba",
                cuit="20-12345678-6",
            )

    def test_login_includes_forced_password_change_flag(self):
        database = fake_db()
        database.clientes.find_one.return_value = {
            "email": "buyer@example.com", "nombre": "Buyer", "tipo": "B2C",
            "activo": True, "password": "hash", "debe_cambiar_password": True,
        }
        with patch.object(auth_routes, "db", database), patch.object(
            auth_routes, "verify_password", return_value=True
        ):
            result = auth_routes.login({"email": "buyer@example.com", "password": "secret"})
        self.assertTrue(result["usuario"]["debe_cambiar_password"])

    def test_customer_can_replace_temporary_password_after_authentication(self):
        database = fake_db()
        database.clientes.find_one.return_value = {
            "_id": ObjectId(), "email": "buyer@example.com", "password": "old-hash",
        }
        with patch.object(auth_routes, "db", database), patch.object(
            auth_routes, "verify_password", return_value=True
        ), patch.object(auth_routes, "hash_password", return_value="new-hash"):
            result = auth_routes.cambiar_password(
                auth_routes.CambiarPassword(
                    password_actual="temporary", password_nueva="a-new-strong-password"
                ),
                {"email": "buyer@example.com"},
            )
        self.assertTrue(result["ok"])
        cambio = database.clientes.update_one.call_args.args[1]["$set"]
        self.assertEqual(cambio["password"], "new-hash")
        self.assertFalse(cambio["debe_cambiar_password"])

    def test_registration_cannot_assign_privileged_fields(self):
        database = fake_db()
        database.clientes.find_one.return_value = None
        database.clientes.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        incoming = Cliente(
            nombre="Cliente",
            email=" Cliente@Example.com ",
            telefono="123",
            password="secret-largo-12",
            rol="ADMIN",
            tipo="B2B",
            empresa="No autorizada",
            cuit="20-12345678-6",
            direccion="Calle 123",
            limite_credito=999999,
        )

        with patch.object(auth_routes, "db", database), patch.object(
            auth_routes, "hash_password", return_value="hashed-password"
        ):
            result = auth_routes.registro(incoming)

        saved = database.clientes.insert_one.call_args.args[0]
        self.assertTrue(result["ok"])
        self.assertEqual(saved["email"], "cliente@example.com")
        self.assertEqual(saved["rol"], "CLIENTE")
        self.assertEqual(saved["tipo"], "B2C")
        self.assertEqual(saved["empresa"], "")
        self.assertEqual(saved["cuit"], "")
        self.assertEqual(saved["direccion"], "")
        self.assertEqual(saved["limite_credito"], 0)
        self.assertEqual(saved["password"], "hashed-password")

    def test_login_normalizes_email_and_returns_verifiable_token(self):
        database = fake_db()
        database.clientes.find_one.return_value = {
            "email": "buyer@example.com", "nombre": "Buyer", "tipo": "B2C",
            "activo": True, "password": "hash"
        }
        with patch.object(auth_routes, "db", database), patch.object(
            auth_routes, "verify_password", return_value=True
        ):
            result = auth_routes.login({"email": " Buyer@Example.com ", "password": "secret"})

        self.assertEqual(database.clientes.find_one.call_args.args[0], {"email": "buyer@example.com"})
        self.assertEqual(jwt_service.decode_token(result["token"])["sub"], "buyer@example.com")

    def test_password_hash_verifies_only_the_original_password(self):
        hashed = password_service.hash_password("correct horse battery staple")
        self.assertNotEqual(hashed, "correct horse battery staple")
        self.assertTrue(password_service.verify_password("correct horse battery staple", hashed))
        self.assertFalse(password_service.verify_password("wrong", hashed))

    def test_bearer_authentication_reads_current_active_user_from_database(self):
        database = fake_db()
        database.clientes.find_one.return_value = {
            "email": "buyer@example.com", "rol": "CLIENTE", "activo": True, "tipo": "B2C"
        }
        token = jwt_service.create_token("buyer@example.com")
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        with patch.object(security_service, "db", database):
            user = security_service.obtener_usuario_actual(credentials)
        self.assertEqual(user["email"], "buyer@example.com")
        self.assertEqual(user["rol"], "CLIENTE")

    def test_missing_or_inactive_user_is_rejected(self):
        with self.assertRaises(HTTPException) as missing:
            security_service.obtener_usuario_actual(None)
        self.assertEqual(missing.exception.status_code, 401)

        database = fake_db()
        database.clientes.find_one.return_value = {"email": "buyer@example.com", "activo": False}
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer", credentials=jwt_service.create_token("buyer@example.com")
        )
        with patch.object(security_service, "db", database):
            with self.assertRaises(HTTPException) as inactive:
                security_service.obtener_usuario_actual(credentials)
        self.assertEqual(inactive.exception.status_code, 401)

    def test_role_and_owner_checks(self):
        with self.assertRaises(HTTPException) as forbidden:
            security_service.verificar_admin({"rol": "CLIENTE"})
        self.assertEqual(forbidden.exception.status_code, 403)
        with self.assertRaises(HTTPException) as other_customer:
            security_service.verificar_propietario_o_admin(
                "other@example.com", {"email": "buyer@example.com", "rol": "CLIENTE"}
            )
        self.assertEqual(other_customer.exception.status_code, 403)
        self.assertIsNone(security_service.verificar_propietario_o_admin(
            "other@example.com", {"email": "admin@example.com", "rol": "ADMIN"}
        ))

    def test_api_rejects_missing_token_before_customer_data_access(self):
        request = make_request("GET", "/pedidos/cliente/buyer@example.com")
        with patch.object(security_service, "db", fake_db()):
            status, body = run_app_request(request)
        self.assertEqual(status, 401)
        self.assertIn("Token inválido", body.decode())

    def test_api_rejects_customer_from_admin_only_route(self):
        database = fake_db()
        database.clientes.find_one.return_value = {
            "email": "buyer@example.com", "rol": "CLIENTE", "activo": True,
        }
        token = jwt_service.create_token("buyer@example.com")
        request = make_request("GET", "/facturas/", headers={"authorization": f"Bearer {token}"})
        with patch.object(security_service, "db", database):
            status, body = run_app_request(request)
        self.assertEqual(status, 403)
        self.assertIn("Acceso denegado", body.decode())


class ValidationAndStockTests(unittest.TestCase):
    def test_product_and_cart_models_reject_invalid_values(self):
        product = {
            "codigo": "A1", "sku": "A1", "nombre": "Producto", "categoria": "General",
            "descripcion": "Descripción", "precio": -1, "stock": 0,
        }
        with self.assertRaises(Exception):
            Producto(**product)
        with self.assertRaises(Exception):
            AgregarCarrito(cliente_email="buyer@example.com", codigo_producto="A1", cantidad=0)

    def test_stock_decrement_uses_atomic_guard_and_increment(self):
        database = fake_db()
        database.productos.update_one.return_value = SimpleNamespace(modified_count=1)
        database.productos.find_one.return_value = {"stock": 3, "stock_minimo": 1, "nombre": "Producto"}
        database.alertas.find_one.return_value = None
        with patch.object(stock_service, "db", database):
            self.assertTrue(stock_service.descontar_stock("A1", 2))
        self.assertEqual(
            database.productos.update_one.call_args.args[0],
            {"codigo": "A1", "stock": {"$gte": 2}},
        )
        self.assertEqual(database.productos.update_one.call_args.args[1], {"$inc": {"stock": -2}})
        database.productos.update_one.reset_mock()
        with patch.object(stock_service, "db", database):
            self.assertFalse(stock_service.descontar_stock("A1", 0))
        database.productos.update_one.assert_not_called()

    def test_public_product_search_escapes_regex_and_filters_inactive_items(self):
        database = fake_db()
        database.productos.find.return_value = []
        with patch.object(producto_routes, "db", database):
            self.assertEqual(producto_routes.buscar_productos(".*"), [])
        query = database.productos.find.call_args.args[0]
        self.assertEqual(query["activo"], True)
        self.assertEqual(query["$or"][0]["nombre"]["$regex"], r"\.\*")

    def test_product_deletion_is_a_soft_deactivation(self):
        database = fake_db()
        database.productos.update_one.return_value = SimpleNamespace(matched_count=1)
        with patch.object(producto_routes, "db", database):
            result = producto_routes.eliminar_producto("A1", {"rol": "ADMIN"})
        self.assertTrue(result["ok"])
        self.assertEqual(database.productos.update_one.call_args.args[1], {"$set": {"activo": False}})

    def test_cart_is_empty_for_owner_and_denies_other_customer(self):
        database = fake_db()
        database.carritos.find_one.return_value = None
        with patch.object(carrito_routes, "db", database):
            result = carrito_routes.ver_carrito(
                "buyer@example.com", {"email": "buyer@example.com", "rol": "CLIENTE"}
            )
            with self.assertRaises(HTTPException) as rejected:
                carrito_routes.ver_carrito(
                    "other@example.com", {"email": "buyer@example.com", "rol": "CLIENTE"}
                )
        self.assertEqual(result["items"], [])
        self.assertEqual(rejected.exception.status_code, 403)
        database.carritos.find_one.assert_called_once()

    def test_coupon_validation_checks_dates_and_use_limit(self):
        now = datetime.now()
        database = fake_db()
        database.cupones.find_one.return_value = {
            "codigo": "SAVE10", "tipo": "PORCENTAJE", "valor": 10,
            "activo": True, "fecha_inicio": now - timedelta(days=1),
            "fecha_fin": now + timedelta(days=1), "usos_maximos": 2, "usos_actuales": 1,
        }
        with patch.object(cupon_service, "db", database):
            self.assertEqual(cupon_service.calcular_descuento(100, "SAVE10"), 10)
        database.cupones.find_one.return_value["usos_actuales"] = 2
        with patch.object(cupon_service, "db", database):
            self.assertIsNone(cupon_service.validar_cupon("SAVE10"))

    def test_excel_importer_maps_rows_to_products(self):
        database = fake_db()
        database.productos.find.return_value = []
        contenido = (
            "codigo,sku,nombre,marca,categoria,descripcion,precio,stock,imagen\n"
            "A1,,Producto,Marca,General,Descripción,25.5,4,https://example.test/a1.png\n"
        ).encode("utf-8")
        with patch.object(excel_service, "db", database):
            resultado = excel_service.importar_productos_excel(contenido, "sample.csv")
        self.assertEqual(resultado["productos_importados"], 1)
        saved = database.productos.insert_many.call_args.args[0][0]
        self.assertEqual(saved["codigo"], "A1")
        self.assertEqual(saved["precio"], 25.5)
        self.assertEqual(saved["sku"], "A1")
        self.assertEqual(saved["stock"], 4)
        self.assertTrue(saved["activo"])

    def test_excel_importer_reads_xlsx_supplier_sheets(self):
        database = fake_db()
        database.productos.find.return_value = []
        contenido = excel_service.io.BytesIO()
        excel_service.pd.DataFrame([{
            "Código producto": "A2", "Nombre producto": "Producto Excel",
            "Categoría": "Repuestos", "Precio venta": 1999.5, "Stock actual": 3,
        }]).to_excel(contenido, index=False)
        with patch.object(excel_service, "db", database):
            resultado = excel_service.previsualizar_productos_excel(contenido.getvalue(), "proveedor.xlsx")
        self.assertEqual(resultado["errores"], [])
        self.assertEqual(resultado["productos"][0]["producto"]["codigo"], "A2")
        self.assertEqual(resultado["productos"][0]["producto"]["precio"], 1999.5)

    def test_excel_preview_reports_invalid_and_repeated_rows_without_writing(self):
        database = fake_db()
        database.productos.find.return_value = []
        contenido = (
            "codigo,nombre,categoria,precio,stock\n"
            "A1,Producto,General,25,4\n"
            "A1,Producto repetido,General,25,4\n"
            "A2,Producto inválido,General,no-es-precio,2\n"
        ).encode("utf-8")
        with patch.object(excel_service, "db", database):
            resultado = excel_service.previsualizar_productos_excel(contenido, "sample.csv")
        self.assertEqual(resultado["total_filas"], 3)
        self.assertEqual(len(resultado["productos"]), 1)
        self.assertEqual(len(resultado["errores"]), 2)
        database.productos.insert_many.assert_not_called()

    def test_excel_preview_blocks_products_that_already_exist(self):
        database = fake_db()
        database.productos.find.return_value = [{"codigo": "A1", "sku": "A1"}]
        contenido = b"codigo,nombre,categoria,precio,stock\nA1,Producto,General,25,4\n"
        with patch.object(excel_service, "db", database):
            resultado = excel_service.previsualizar_productos_excel(contenido, "sample.csv")
        self.assertEqual(resultado["productos"], [])
        self.assertIn("Ya existe", resultado["errores"][0]["mensaje"])

    def test_excel_import_keeps_supplier_name_on_each_product(self):
        database = fake_db()
        database.productos.find.return_value = []
        contenido = (
            "codigo,nombre,categoria,precio,stock,proveedor\n"
            "A1,Producto,General,25,4,Proveedor Norte\n"
        ).encode("utf-8")
        with patch.object(excel_service, "db", database):
            resultado = excel_service.previsualizar_productos_excel(contenido, "sample.csv")
        self.assertEqual(resultado["productos"][0]["producto"]["proveedor"], "Proveedor Norte")

    def test_supplier_creation_and_shipping_rate_are_persisted(self):
        database = fake_db()
        database.proveedores.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        database.envios.find_one.return_value = {
            "_id": "tarifa_fija", "monto": 4200.5, "activa": True,
        }
        with patch.object(proveedores_routes, "db", database), patch.object(
            envios_routes, "db", database
        ):
            proveedor = proveedores_routes.crear_proveedor(
                CrearProveedor(empresa="Proveedor Norte", sitio_web="https://proveedor.test")
            )
            tarifa = envios_routes.obtener_tarifa_envio()
        self.assertTrue(proveedor["ok"])
        self.assertEqual(database.proveedores.insert_one.call_args.args[0]["empresa"], "Proveedor Norte")
        self.assertTrue(tarifa["activa"])
        self.assertEqual(tarifa["monto"], 4200.5)

    def test_checkout_uses_catalog_price_tax_and_reserves_stock(self):
        database = fake_db()
        cart_id = ObjectId()
        order_id = ObjectId()
        database.carritos.find_one.return_value = {
            "_id": cart_id,
            "items": [{"codigo": "A1", "cantidad": 2, "precio": 0.01, "nombre": "falso"}],
        }
        database.carritos.update_one.return_value = SimpleNamespace(modified_count=1)
        database.productos.find_one.return_value = {
            "codigo": "A1", "sku": "SKU-A1", "nombre": "Producto real", "precio": 100,
        }
        database.pedidos.insert_one.return_value = SimpleNamespace(inserted_id=order_id)
        with patch.object(pedido_routes, "db", database), patch.object(
            pedido_routes, "descontar_stock", return_value=True
        ):
            result = pedido_routes.crear_desde_carrito(
                CrearPedido(cliente_email="spoof@example.com"),
                {"email": "buyer@example.com"},
            )
        saved = database.pedidos.insert_one.call_args.args[0]
        self.assertEqual(saved["cliente_email"], "buyer@example.com")
        self.assertEqual(saved["items"][0]["precio"], 100.0)
        self.assertEqual(saved["items"][0]["nombre"], "Producto real")
        self.assertEqual(saved["subtotal"], 200.0)
        # Precios con IVA incluido: el total es el precio tal cual (sin +21%).
        self.assertEqual(saved["iva"], 34.71)
        self.assertEqual(saved["neto_gravado"], 165.29)
        self.assertTrue(saved["iva_incluido"])
        self.assertEqual(result["total"], 200.0)
        self.assertEqual(result["costo_envio"], 0.0)
        database.carritos.delete_one.assert_called_once()

    def test_checkout_adds_server_configured_delivery_fee_to_order_total(self):
        database = fake_db()
        cart_id = ObjectId()
        database.carritos.find_one.return_value = {
            "_id": cart_id,
            "items": [{"codigo": "A1", "cantidad": 2}],
        }
        database.carritos.update_one.return_value = SimpleNamespace(modified_count=1)
        database.productos.find_one.return_value = {
            "codigo": "A1", "nombre": "Producto", "precio": 100,
        }
        database.envios.find_one.return_value = {"monto": 750, "activa": True}
        database.pedidos.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        with patch.object(pedido_routes, "db", database), patch.object(
            pedido_routes, "descontar_stock", return_value=True
        ):
            resultado = pedido_routes.crear_desde_carrito(
                CrearPedido(
                    cliente_email="buyer@example.com", tipo_entrega="ENVIO",
                    direccion_envio="Calle 123, Tandil",
                ),
                {"email": "buyer@example.com"},
            )
        pedido = database.pedidos.insert_one.call_args.args[0]
        self.assertEqual(pedido["tipo_entrega"], "ENVIO")
        self.assertEqual(pedido["direccion_envio"], "Calle 123, Tandil")
        self.assertEqual(pedido["costo_envio"], 750.0)
        self.assertEqual(pedido["total"], 950.0)
        self.assertEqual(resultado["total"], 950.0)
        self.assertEqual(resultado["costo_envio"], 750.0)

    def test_checkout_rejects_delivery_until_shipping_fee_is_set(self):
        database = fake_db()
        database.carritos.find_one.return_value = {
            "_id": ObjectId(), "items": [{"codigo": "A1", "cantidad": 1}],
        }
        database.productos.find_one.return_value = {
            "codigo": "A1", "nombre": "Producto", "precio": 100,
        }
        database.envios.find_one.return_value = None
        with patch.object(pedido_routes, "db", database), patch.object(
            pedido_routes, "descontar_stock"
        ) as reserva:
            with self.assertRaises(HTTPException) as rejected:
                pedido_routes.crear_desde_carrito(
                    CrearPedido(
                        cliente_email="buyer@example.com", tipo_entrega="ENVIO",
                        direccion_envio="Calle 123, Tandil",
                    ),
                    {"email": "buyer@example.com"},
                )
        self.assertEqual(rejected.exception.status_code, 409)
        reserva.assert_not_called()

    def test_checkout_releases_previous_reservations_when_stock_runs_out(self):
        database = fake_db()
        database.carritos.find_one.return_value = {
            "_id": ObjectId(),
            "items": [{"codigo": "A1", "cantidad": 1}, {"codigo": "A2", "cantidad": 2}],
        }
        database.carritos.update_one.return_value = SimpleNamespace(modified_count=1)
        database.productos.find_one.side_effect = [
            {"codigo": "A1", "nombre": "Uno", "precio": 10},
            {"codigo": "A2", "nombre": "Dos", "precio": 20},
        ]
        with patch.object(pedido_routes, "db", database), patch.object(
            pedido_routes, "descontar_stock", side_effect=[True, False]
        ), patch.object(pedido_routes, "aumentar_stock") as restore:
            with self.assertRaises(HTTPException) as rejected:
                pedido_routes.crear_desde_carrito(
                    CrearPedido(cliente_email="buyer@example.com"), {"email": "buyer@example.com"}
                )
        self.assertEqual(rejected.exception.status_code, 409)
        restore.assert_called_once_with("A1", 1)
        database.pedidos.insert_one.assert_not_called()
        self.assertEqual(database.carritos.update_one.call_count, 2)

    def test_duplicate_checkout_claim_is_rejected(self):
        database = fake_db()
        database.carritos.find_one.return_value = {"_id": ObjectId(), "items": [{"codigo": "A1", "cantidad": 1}]}
        database.carritos.update_one.return_value = SimpleNamespace(modified_count=0)
        database.productos.find_one.return_value = {"codigo": "A1", "nombre": "Producto", "precio": 10}
        with patch.object(pedido_routes, "db", database), patch.object(pedido_routes, "descontar_stock") as reserve:
            with self.assertRaises(HTTPException) as rejected:
                pedido_routes.crear_desde_carrito(
                    CrearPedido(cliente_email="buyer@example.com"), {"email": "buyer@example.com"}
                )
        self.assertEqual(rejected.exception.status_code, 409)
        reserve.assert_not_called()

    def test_stock_return_is_idempotent(self):
        database = fake_db()
        order_id = ObjectId()
        database.pedidos.find_one_and_update.side_effect = [
            {"items": [{"codigo": "A1", "cantidad": 3}]}, None
        ]
        database.pedidos.find_one.return_value = {"stock_devuelto": True}
        with patch.object(pedido_service, "db", database), patch.object(pedido_service, "aumentar_stock") as restore:
            self.assertTrue(pedido_service.devolver_stock_pedido(str(order_id)))
            self.assertTrue(pedido_service.devolver_stock_pedido(str(order_id)))
        restore.assert_called_once_with("A1", 3)

    def test_paid_order_cannot_be_cancelled(self):
        database = fake_db()
        database.pedidos.find_one.return_value = {"estado": "PAGADO", "estado_pago": "APROBADO"}
        with patch.object(pedido_routes, "db", database), patch.object(pedido_routes, "devolver_stock_pedido") as restore:
            with self.assertRaises(HTTPException) as rejected:
                pedido_routes.cancelar_pedido(str(ObjectId()), {"rol": "ADMIN"})
        self.assertEqual(rejected.exception.status_code, 409)
        restore.assert_not_called()


class PaymentAndInvoiceTests(unittest.TestCase):
    def test_webhook_signature_accepts_valid_and_rejects_tampered_manifest(self):
        valid = make_signature("PAY-123", "request-1")
        self.assertTrue(mercadopago_service.validar_firma_webhook(valid, "request-1", "PAY-123"))
        self.assertFalse(mercadopago_service.validar_firma_webhook(valid, "request-2", "PAY-123"))
        self.assertFalse(mercadopago_service.validar_firma_webhook("", "request-1", "PAY-123"))

    def test_webhook_rejects_missing_or_mismatched_signed_id(self):
        request = make_request("POST", "/webhook/?type=payment", {"data": {"id": "pay-1"}})
        with self.assertRaises(HTTPException) as missing:
            asyncio.run(webhook_routes.recibir_webhook(request))
        self.assertEqual(missing.exception.status_code, 400)

        request = make_request(
            "POST", "/webhook/?type=payment&data.id=pay-1", {"data": {"id": "pay-2"}}
        )
        with self.assertRaises(HTTPException) as mismatch:
            asyncio.run(webhook_routes.recibir_webhook(request))
        self.assertEqual(mismatch.exception.status_code, 400)

    def test_approved_webhook_marks_payment_and_creates_invoice(self):
        order_id = str(ObjectId())
        payment_id = "pay-123"
        request_id = "request-123"
        database = fake_db()
        database.pedidos.find_one.return_value = {
            "total": 242.0, "cliente_email": "buyer@example.com"
        }
        database.pagos.find_one.return_value = None
        request = make_request(
            "POST",
            f"/webhook/?type=payment&data.id={payment_id}",
            {"data": {"id": payment_id}},
            {
                "x-signature": make_signature(payment_id, request_id),
                "x-request-id": request_id,
            },
        )
        with patch.object(webhook_routes, "db", database), patch.object(
            webhook_routes, "obtener_pago",
            return_value={"status": 200, "response": {
                "status": "approved", "transaction_amount": 242.0,
                "external_reference": order_id,
            }},
        ), patch.object(webhook_routes, "marcar_pagado", return_value=True) as mark_paid, patch.object(
            webhook_routes, "registrar_pago"
        ) as register_payment, patch.object(
            webhook_routes, "crear_factura", return_value={"numero": 10}
        ) as create_invoice:
            result = asyncio.run(webhook_routes.recibir_webhook(request))
        self.assertTrue(result["ok"])
        mark_paid.assert_called_once_with(order_id)
        register_payment.assert_called_once()
        create_invoice.assert_called_once_with(order_id)

    def test_webhook_retries_on_amount_mismatch_and_does_not_mark_paid(self):
        order_id = str(ObjectId())
        payment_id = "pay-456"
        request_id = "request-456"
        database = fake_db()
        database.pedidos.find_one.return_value = {"total": 242.0, "cliente_email": "buyer@example.com"}
        database.pagos.find_one.return_value = None
        request = make_request(
            "POST", f"/webhook/?type=payment&data.id={payment_id}", {"data": {"id": payment_id}},
            {"x-signature": make_signature(payment_id, request_id), "x-request-id": request_id},
        )
        with patch.object(webhook_routes, "db", database), patch.object(
            webhook_routes, "obtener_pago",
            return_value={"status": 200, "response": {
                "status": "approved", "transaction_amount": 1.0, "external_reference": order_id,
            }},
        ), patch.object(webhook_routes, "marcar_pagado") as mark_paid, patch.object(
            webhook_routes.logging, "exception"
        ) as log_exception:
            with self.assertRaises(HTTPException) as rejected:
                asyncio.run(webhook_routes.recibir_webhook(request))
        self.assertEqual(rejected.exception.status_code, 500)
        mark_paid.assert_not_called()
        log_exception.assert_called_once()

    def test_rejected_webhook_returns_reserved_stock(self):
        order_id = str(ObjectId())
        payment_id = "pay-rejected"
        request_id = "request-rejected"
        database = fake_db()
        database.pedidos.find_one.return_value = {"total": 242.0, "cliente_email": "buyer@example.com"}
        database.pagos.find_one.return_value = None
        request = make_request(
            "POST", f"/webhook/?type=payment&data.id={payment_id}", {"data": {"id": payment_id}},
            {"x-signature": make_signature(payment_id, request_id), "x-request-id": request_id},
        )
        with patch.object(webhook_routes, "db", database), patch.object(
            webhook_routes, "obtener_pago",
            return_value={"status": 200, "response": {
                "status": "rejected", "transaction_amount": 242.0, "external_reference": order_id,
            }},
        ), patch.object(webhook_routes, "marcar_rechazado", return_value=True), patch.object(
            webhook_routes, "devolver_stock_pedido"
        ) as restore, patch.object(webhook_routes, "registrar_pago") as register_payment:
            result = asyncio.run(webhook_routes.recibir_webhook(request))
        self.assertTrue(result["ok"])
        restore.assert_called_once_with(order_id)
        register_payment.assert_called_once()

    def test_invoice_requires_approved_payment_and_is_idempotent(self):
        order_id = ObjectId()
        database = fake_db()
        database.facturas.find_one.return_value = None
        database.pedidos.find_one.return_value = {"_id": order_id, "estado_pago": "PENDIENTE"}
        with patch.object(factura_service, "db", database), patch.object(
            factura_service, "obtener_numero_factura"
        ) as next_number:
            self.assertIsNone(factura_service.crear_factura(order_id))
        next_number.assert_not_called()
        database.facturas.insert_one.assert_not_called()

        database.pedidos.find_one.return_value = {
            "_id": order_id, "estado_pago": "APROBADO", "cliente_email": "buyer@example.com",
            "subtotal": 200, "descuento": 0, "iva": 42, "total": 242,
        }
        with patch.object(factura_service, "db", database), patch.object(
            factura_service, "obtener_numero_factura", return_value=9
        ):
            created = factura_service.crear_factura(order_id)
        self.assertEqual(created["numero"], 9)
        database.facturas.insert_one.assert_called_once()

        database.facturas.find_one.return_value = {"numero": 9, "pedido_id": str(order_id)}
        with patch.object(factura_service, "db", database):
            existing = factura_service.crear_factura(order_id)
        self.assertEqual(existing["numero"], 9)
        self.assertEqual(database.facturas.insert_one.call_count, 1)

    def test_manual_invoice_rejects_unpaid_order(self):
        database = fake_db()
        database.pedidos.find_one.return_value = {"estado_pago": "PENDIENTE"}
        with patch.object(factura_routes, "db", database):
            with self.assertRaises(HTTPException) as rejected:
                factura_routes.generar_factura_manual(str(ObjectId()), {"rol": "ADMIN"})
        self.assertEqual(rejected.exception.status_code, 409)

    def test_payment_registration_updates_existing_payment_instead_of_inserting(self):
        database = fake_db()
        existing = {"_id": ObjectId(), "payment_id": "same-payment", "pedido_id": "order-1"}
        database.pagos.find_one.return_value = existing
        with patch.object(pago_service, "db", database):
            payment = pago_service.registrar_pago(
                "order-1", "buyer@example.com", "same-payment", 242, "APROBADO"
            )
        self.assertEqual(payment["estado"], "APROBADO")
        database.pagos.insert_one.assert_not_called()
        database.pagos.update_one.assert_called_once()

    def test_invoice_pdf_is_generated(self):
        from services.pdf_service import generar_factura_pdf

        order_id = str(ObjectId())
        pdf = generar_factura_pdf(
            {"numero": 9, "pedido_id": order_id, "fecha": datetime.now()},
            {"cliente_email": "buyer@example.com", "estado_pago": "APROBADO", "items": [
                {"codigo": "A1", "nombre": "Producto", "cantidad": 2, "precio": 100, "subtotal": 200}
            ], "subtotal": 200, "descuento": 0, "iva": 42, "total": 242},
        )
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreater(len(pdf), 500)


def _imagen_de_prueba(formato="PNG", tamano=(2000, 3000), modo="RGB"):
    import io
    from PIL import Image
    buffer = io.BytesIO()
    Image.new(modo, tamano, (40, 73, 154) if modo == "RGB" else (40, 73, 154, 128)).save(buffer, format=formato)
    return buffer.getvalue()


def _upload(contenido, content_type="image/png", nombre="placa.png"):
    import io
    from starlette.datastructures import Headers, UploadFile
    return UploadFile(
        file=io.BytesIO(contenido),
        filename=nombre,
        headers=Headers({"content-type": content_type}),
    )


class OfertasTests(unittest.TestCase):
    ADMIN = {"rol": "ADMIN", "email": "admin@example.com"}

    def test_public_list_filters_active_and_current_without_image_bytes(self):
        database = fake_db()
        cursor = Mock()
        oferta_id = ObjectId()
        cursor.sort.return_value = [{
            "_id": oferta_id, "titulo": "Llaves", "enlace": "/productos/A1",
            "orden": 0, "ancho": 1080, "alto": 1920, "version": "abc",
        }]
        database.ofertas.find.return_value = cursor
        with patch.object(ofertas_routes, "db", database), \
                patch.object(ofertas_routes, "hoy_argentina", return_value="2026-12-18"):
            resultado = ofertas_routes.listar_ofertas_publicas()
        filtro, proyeccion = database.ofertas.find.call_args.args
        self.assertEqual(filtro["activa"], True)
        self.assertIn({"desde": {"$lte": "2026-12-18"}}, filtro["$and"][0]["$or"])
        self.assertIn({"hasta": {"$gte": "2026-12-18"}}, filtro["$and"][1]["$or"])
        self.assertEqual(proyeccion, {"imagen": 0})
        self.assertEqual(resultado[0]["id"], str(oferta_id))
        self.assertEqual(resultado[0]["imagen_url"], f"/ofertas/{oferta_id}/imagen?v=abc")
        self.assertNotIn("imagen", resultado[0])
        self.assertNotIn("activa", resultado[0])

    def test_public_list_through_asgi_does_not_require_token(self):
        database = fake_db()
        cursor = Mock()
        cursor.sort.return_value = []
        database.ofertas.find.return_value = cursor
        with patch.object(ofertas_routes, "db", database):
            status, body = run_app_request(make_request("GET", "/ofertas/"))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), [])

    def test_admin_routes_reject_customers(self):
        database = fake_db()
        database.clientes.find_one.return_value = {
            "email": "buyer@example.com", "rol": "CLIENTE", "activo": True,
        }
        token = jwt_service.create_token("buyer@example.com")
        with patch.object(security_service, "db", database):
            status, _ = run_app_request(make_request(
                "GET", "/ofertas/admin", headers={"authorization": f"Bearer {token}"}
            ))
            status_delete, _ = run_app_request(make_request(
                "DELETE", f"/ofertas/{ObjectId()}", headers={"authorization": f"Bearer {token}"}
            ))
        self.assertEqual(status, 403)
        self.assertEqual(status_delete, 403)
        status_sin_token, _ = run_app_request(make_request("GET", "/ofertas/admin"))
        self.assertEqual(status_sin_token, 401)

    def test_create_converts_to_webp_resizes_and_stores_bytes(self):
        from PIL import Image
        import io
        database = fake_db()
        database.ofertas.find_one.return_value = {"orden": 4}
        database.ofertas.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        archivo = _upload(_imagen_de_prueba())
        with patch.object(ofertas_routes, "db", database):
            resultado = asyncio.run(ofertas_routes.crear_oferta(
                archivo=archivo, titulo="  Juego de llaves  ", enlace="/productos/EMYH1350",
                desde="2026-12-18", hasta="2026-12-31", activa=True, orden=None, _=self.ADMIN,
            ))
        documento = database.ofertas.insert_one.call_args.args[0]
        self.assertEqual(documento["content_type"], "image/webp")
        self.assertEqual(documento["titulo"], "Juego de llaves")
        self.assertEqual(documento["orden"], 5)
        self.assertEqual((documento["ancho"], documento["alto"]), (1600, 2400))
        with Image.open(io.BytesIO(bytes(documento["imagen"]))) as guardada:
            self.assertEqual(guardada.format, "WEBP")
            self.assertEqual(guardada.size, (1600, 2400))
        self.assertTrue(resultado["ok"])
        self.assertNotIn("imagen", resultado["oferta"])

    def test_create_keeps_small_images_and_transparency(self):
        database = fake_db()
        database.ofertas.find_one.return_value = None
        database.ofertas.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        archivo = _upload(_imagen_de_prueba(tamano=(800, 800), modo="RGBA"))
        with patch.object(ofertas_routes, "db", database):
            asyncio.run(ofertas_routes.crear_oferta(
                archivo=archivo, titulo=None, enlace=None, desde=None, hasta=None,
                activa=True, orden=None, _=self.ADMIN,
            ))
        documento = database.ofertas.insert_one.call_args.args[0]
        self.assertEqual((documento["ancho"], documento["alto"]), (800, 800))
        self.assertEqual(documento["orden"], 0)
        self.assertIsNone(documento["desde"])

    def test_create_rejects_bad_type_fake_image_oversize_and_external_link(self):
        database = fake_db()
        casos = [
            (_upload(b"GIF89a", "image/gif", "a.gif"), {}, 400),
            (_upload(b"esto no es una imagen", "image/png"), {}, 400),
            (_upload(_imagen_de_prueba("GIF"), "image/png"), {}, 400),
            (_upload(b"0" * (4 * 1024 * 1024 + 1), "image/jpeg"), {}, 413),
            (_upload(_imagen_de_prueba(tamano=(10, 10))), {"enlace": "https://malo.example"}, 400),
            (_upload(_imagen_de_prueba(tamano=(10, 10))), {"enlace": "//malo.example"}, 400),
            (_upload(_imagen_de_prueba(tamano=(10, 10))), {"desde": "2026-12-31", "hasta": "2026-12-01"}, 400),
        ]
        for archivo, extra, codigo in casos:
            argumentos = dict(titulo=None, enlace=None, desde=None, hasta=None, activa=True, orden=None)
            argumentos.update(extra)
            with self.subTest(extra=extra, codigo=codigo), patch.object(ofertas_routes, "db", database):
                with self.assertRaises(HTTPException) as error:
                    asyncio.run(ofertas_routes.crear_oferta(archivo=archivo, _=self.ADMIN, **argumentos))
                self.assertEqual(error.exception.status_code, codigo)
        database.ofertas.insert_one.assert_not_called()

    def test_image_endpoint_serves_bytes_with_cache_headers(self):
        from bson import Binary
        database = fake_db()
        database.ofertas.find_one.return_value = {
            "imagen": Binary(b"RIFFwebp"), "content_type": "image/webp", "version": "v1",
        }
        with patch.object(ofertas_routes, "db", database):
            respuesta = ofertas_routes.obtener_imagen_oferta(str(ObjectId()))
        self.assertEqual(respuesta.body, b"RIFFwebp")
        self.assertEqual(respuesta.media_type, "image/webp")
        self.assertIn("max-age", respuesta.headers["cache-control"])
        database.ofertas.find_one.return_value = None
        with patch.object(ofertas_routes, "db", database):
            with self.assertRaises(HTTPException) as error:
                ofertas_routes.obtener_imagen_oferta(str(ObjectId()))
        self.assertEqual(error.exception.status_code, 404)
        with self.assertRaises(HTTPException) as error:
            ofertas_routes.obtener_imagen_oferta("no-es-un-id")
        self.assertEqual(error.exception.status_code, 404)

    def test_patch_updates_only_sent_fields_and_can_clear_dates(self):
        database = fake_db()
        oferta_id = ObjectId()
        database.ofertas.find_one.return_value = {
            "_id": oferta_id, "activa": True, "orden": 1, "desde": "2026-12-01", "hasta": "2026-12-31",
        }
        datos = ofertas_routes.ActualizarOferta(activa=False, hasta=None)
        with patch.object(ofertas_routes, "db", database):
            resultado = ofertas_routes.actualizar_oferta(str(oferta_id), datos, self.ADMIN)
        self.assertEqual(
            database.ofertas.update_one.call_args.args[1],
            {"$set": {"activa": False, "hasta": None}},
        )
        self.assertFalse(resultado["oferta"]["activa"])
        database.ofertas.find_one.return_value = {
            "_id": oferta_id, "activa": True, "orden": 1, "desde": "2026-12-01", "hasta": "2026-12-31",
        }
        with patch.object(ofertas_routes, "db", database):
            with self.assertRaises(HTTPException) as error:
                ofertas_routes.actualizar_oferta(
                    str(oferta_id), ofertas_routes.ActualizarOferta(desde="2027-01-10"), self.ADMIN
                )
        self.assertEqual(error.exception.status_code, 400)

    def test_reorder_and_delete(self):
        database = fake_db()
        ids = [str(ObjectId()), str(ObjectId())]
        with patch.object(ofertas_routes, "db", database):
            ofertas_routes.reordenar_ofertas(ofertas_routes.ReordenarOfertas(ids=ids), self.ADMIN)
        self.assertEqual(database.ofertas.update_one.call_args_list[1].args[1], {"$set": {"orden": 1}})
        database.ofertas.delete_one.return_value = SimpleNamespace(deleted_count=0)
        with patch.object(ofertas_routes, "db", database):
            with self.assertRaises(HTTPException) as error:
                ofertas_routes.eliminar_oferta(ids[0], self.ADMIN)
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
