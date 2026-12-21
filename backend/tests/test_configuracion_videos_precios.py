"""Pruebas de configuración pública (WhatsApp), videos y precios base × coeficiente."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bson import ObjectId
from fastapi import HTTPException

# Reutiliza el entorno aislado (variables falsas, sin Mongo real) de test_backend.
from tests.test_backend import fake_db, make_request, run_app_request  # noqa: E402
import routes.configuracion as configuracion_routes
import routes.productos as producto_routes
import routes.videos as videos_routes
import services.jwt_service as jwt_service
import services.margen_service as margen_service
import services.security_service as security_service
from services.precio_service import producto_para_usuario

ADMIN = {"rol": "ADMIN", "email": "admin@example.com"}


def _token_cliente():
    database = fake_db()
    database.clientes.find_one.return_value = {
        "email": "buyer@example.com", "rol": "CLIENTE", "activo": True,
    }
    return database, jwt_service.create_token("buyer@example.com")


class ConfiguracionTests(unittest.TestCase):
    def test_publica_devuelve_valores_por_defecto_sin_token(self):
        database = fake_db()
        database.configuracion.find_one.return_value = None
        with patch.object(configuracion_routes, "db", database):
            status, body = run_app_request(make_request("GET", "/configuracion/publica"))
        self.assertEqual(status, 200)
        datos = json.loads(body)
        self.assertTrue(datos["whatsapp_activo"])
        self.assertEqual(datos["whatsapp_numero"], "5492494318727")
        self.assertEqual(datos["whatsapp_mensaje"], "Hola, quiero hacer una consulta")
        database.configuracion.find_one.assert_called_with({"_id": "tienda"})

    def test_publica_respeta_lo_guardado(self):
        database = fake_db()
        database.configuracion.find_one.return_value = {
            "_id": "tienda", "whatsapp_activo": False, "whatsapp_numero": "5491100000000",
        }
        with patch.object(configuracion_routes, "db", database):
            datos = configuracion_routes.obtener_configuracion_publica()
        self.assertFalse(datos["whatsapp_activo"])
        self.assertEqual(datos["whatsapp_numero"], "5491100000000")
        self.assertEqual(datos["whatsapp_mensaje"], "Hola, quiero hacer una consulta")

    def test_patch_normaliza_numero_y_guarda_solo_lo_enviado(self):
        database = fake_db()
        database.configuracion.find_one.return_value = None
        datos = configuracion_routes.ActualizarConfiguracion(whatsapp_numero="+54 9 249 431-8727", whatsapp_activo=False)
        with patch.object(configuracion_routes, "db", database):
            configuracion_routes.actualizar_configuracion(datos, ADMIN)
        filtro, actualizacion = database.configuracion.update_one.call_args.args
        self.assertEqual(filtro, {"_id": "tienda"})
        self.assertEqual(actualizacion["$set"]["whatsapp_numero"], "5492494318727")
        self.assertFalse(actualizacion["$set"]["whatsapp_activo"])
        self.assertNotIn("whatsapp_mensaje", actualizacion["$set"])
        self.assertTrue(database.configuracion.update_one.call_args.kwargs["upsert"])

    def test_patch_rechaza_numero_corto_mensaje_vacio_y_sin_cambios(self):
        database = fake_db()
        casos = [
            configuracion_routes.ActualizarConfiguracion(whatsapp_numero="123"),
            configuracion_routes.ActualizarConfiguracion(whatsapp_mensaje="   "),
            configuracion_routes.ActualizarConfiguracion(),
        ]
        for datos in casos:
            with self.subTest(datos=datos), patch.object(configuracion_routes, "db", database):
                with self.assertRaises(HTTPException) as error:
                    configuracion_routes.actualizar_configuracion(datos, ADMIN)
                self.assertEqual(error.exception.status_code, 400)
        database.configuracion.update_one.assert_not_called()

    def test_patch_requiere_admin(self):
        database, token = _token_cliente()
        with patch.object(security_service, "db", database):
            status, _ = run_app_request(make_request(
                "PATCH", "/configuracion/", body={"whatsapp_activo": False},
                headers={"authorization": f"Bearer {token}"},
            ))
        self.assertEqual(status, 403)
        status, _ = run_app_request(make_request("PATCH", "/configuracion/", body={"whatsapp_activo": False}))
        self.assertEqual(status, 401)


class VideosTests(unittest.TestCase):
    def test_extrae_id_de_distintos_formatos(self):
        for url in (
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com/watch?feature=share&v=dQw4w9WgXcQ",
            "https://youtu.be/dQw4w9WgXcQ?si=abc",
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
            "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
        ):
            with self.subTest(url=url):
                self.assertEqual(videos_routes.extraer_id_youtube(url), "dQw4w9WgXcQ")
        for malo in ("https://vimeo.com/123", "https://malo.example/watch?v=dQw4w9WgXcQ", "texto"):
            with self.subTest(malo=malo), self.assertRaises(HTTPException):
                videos_routes.extraer_id_youtube(malo)

    def test_listado_publico_sin_token(self):
        database = fake_db()
        cursor = Mock()
        cursor.sort.return_value = [{"_id": ObjectId(), "titulo": "Taladro", "youtube_id": "dQw4w9WgXcQ", "orden": 0}]
        database.videos.find.return_value = cursor
        with patch.object(videos_routes, "db", database):
            status, body = run_app_request(make_request("GET", "/videos/"))
        self.assertEqual(status, 200)
        video = json.loads(body)[0]
        self.assertEqual(video["miniatura"], "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg")
        self.assertEqual(video["url"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    def test_crear_guarda_id_y_orden_y_rechaza_duplicado(self):
        database = fake_db()
        database.videos.count_documents.return_value = 0
        database.videos.find_one.side_effect = [None, {"orden": 2}]
        database.videos.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        with patch.object(videos_routes, "db", database):
            resultado = videos_routes.crear_video(
                videos_routes.CrearVideo(titulo="  Uso del taladro ", url="https://youtu.be/dQw4w9WgXcQ"), ADMIN
            )
        documento = database.videos.insert_one.call_args.args[0]
        self.assertEqual(documento["titulo"], "Uso del taladro")
        self.assertEqual(documento["youtube_id"], "dQw4w9WgXcQ")
        self.assertEqual(documento["orden"], 3)
        self.assertTrue(resultado["ok"])

        database.videos.find_one.side_effect = None
        database.videos.find_one.return_value = {"youtube_id": "dQw4w9WgXcQ"}
        with patch.object(videos_routes, "db", database), self.assertRaises(HTTPException) as error:
            videos_routes.crear_video(
                videos_routes.CrearVideo(titulo="Otro", url="https://youtu.be/dQw4w9WgXcQ"), ADMIN
            )
        self.assertEqual(error.exception.status_code, 409)

    def test_eliminar_y_permisos(self):
        database = fake_db()
        database.videos.delete_one.return_value = SimpleNamespace(deleted_count=0)
        with patch.object(videos_routes, "db", database), self.assertRaises(HTTPException) as error:
            videos_routes.eliminar_video(str(ObjectId()), ADMIN)
        self.assertEqual(error.exception.status_code, 404)
        with self.assertRaises(HTTPException):
            videos_routes.eliminar_video("no-es-id", ADMIN)
        database, token = _token_cliente()
        with patch.object(security_service, "db", database):
            status, _ = run_app_request(make_request(
                "POST", "/videos/", body={"titulo": "x", "url": "https://youtu.be/dQw4w9WgXcQ"},
                headers={"authorization": f"Bearer {token}"},
            ))
        self.assertEqual(status, 403)


class PreciosTests(unittest.TestCase):
    def test_calculo_y_redondeo(self):
        self.assertEqual(margen_service.redondear(1234.5), 1235.0)
        self.assertEqual(margen_service.redondear(1234.56, "centavos"), 1234.56)
        self.assertEqual(margen_service.redondear(1234, "10"), 1230.0)
        self.assertEqual(margen_service.redondear(1250, "100"), 1300.0)
        cambio = margen_service.calcular_cambio({"codigo": "A", "precio": 1000}, coeficiente=1.25)
        self.assertEqual(cambio["precio_base"], 1000)
        self.assertEqual(cambio["precio_nuevo"], 1250)
        self.assertIsNone(margen_service.calcular_cambio({"codigo": "B"}, coeficiente=1.2))
        self.assertEqual(margen_service.coeficiente_desde_porcentaje(35), 1.35)
        with self.assertRaises(HTTPException):
            margen_service.validar_coeficiente(0)

    def test_sin_base_usa_precio_actual_y_coeficiente_uno(self):
        cambio = margen_service.calcular_cambio({"codigo": "A", "precio": 10783.0}, coeficiente=1.0)
        self.assertEqual(cambio["precio_nuevo"], 10783.0)
        self.assertEqual(cambio["coeficiente_actual"], 1.0)

    def test_patch_individual_dry_run_no_guarda(self):
        database = fake_db()
        database.productos.find_one.return_value = {"codigo": "A1", "precio": 1000.0, "activo": True}
        with patch.object(producto_routes, "db", database):
            resultado = producto_routes.cambiar_precio_producto(
                "A1", producto_routes.CambioPrecio(porcentaje=20, dry_run=True), ADMIN
            )
        self.assertEqual(resultado["precio_nuevo"], 1200.0)
        database.productos.update_one.assert_not_called()

    def test_patch_individual_guarda_base_coeficiente_y_precio(self):
        database = fake_db()
        database.productos.find_one.return_value = {
            "codigo": "A1", "precio": 1100.0, "precio_base": 1000.0, "coeficiente": 1.1, "activo": True,
        }
        with patch.object(producto_routes, "db", database):
            producto_routes.cambiar_precio_producto(
                "A1", producto_routes.CambioPrecio(precio_base=2000, coeficiente=1.3), ADMIN
            )
        self.assertEqual(
            database.productos.update_one.call_args.args[1],
            {"$set": {"precio_base": 2000.0, "coeficiente": 1.3, "precio": 2600.0}},
        )

    def test_patch_individual_valida(self):
        database = fake_db()
        database.productos.find_one.return_value = {"codigo": "A1", "activo": True}
        casos = [
            producto_routes.CambioPrecio(),
            producto_routes.CambioPrecio(coeficiente=1.2, porcentaje=20),
            producto_routes.CambioPrecio(coeficiente=1.2),  # sin precio ni base
            producto_routes.CambioPrecio(coeficiente=50),
        ]
        for datos in casos:
            with self.subTest(datos=datos), patch.object(producto_routes, "db", database):
                with self.assertRaises(HTTPException) as error:
                    producto_routes.cambiar_precio_producto("A1", datos, ADMIN)
                self.assertEqual(error.exception.status_code, 400)
        database.productos.find_one.return_value = None
        with patch.object(producto_routes, "db", database), self.assertRaises(HTTPException) as error:
            producto_routes.cambiar_precio_producto("X", producto_routes.CambioPrecio(coeficiente=1.2), ADMIN)
        self.assertEqual(error.exception.status_code, 404)

    def test_masivo_vista_previa_y_aplicar(self):
        productos = [
            {"codigo": "H1", "precio": 1000.0, "categoria": "Herramientas", "activo": True},
            {"codigo": "H2", "precio": 2000.0, "precio_base": 1500.0, "coeficiente": 1.0, "categoria": "Herramientas", "activo": True},
            {"codigo": "H3", "categoria": "Herramientas", "activo": True},
        ]
        database = fake_db()
        database.productos.find.return_value = productos
        with patch.object(producto_routes, "db", database):
            previa = producto_routes.cambiar_precios_masivo(
                producto_routes.CambioPrecioMasivo(rubro="Herramientas", porcentaje=10), ADMIN
            )
        self.assertEqual(database.productos.find.call_args.args[0], {"activo": True, "categoria": "Herramientas"})
        self.assertTrue(previa["dry_run"])
        self.assertEqual(previa["afectados"], 2)
        self.assertEqual(previa["sin_precio_base"], 1)
        self.assertEqual([c["precio_nuevo"] for c in previa["vista_previa"]], [1100.0, 1650.0])
        self.assertEqual(previa["bajan"], 1)
        database.productos.update_one.assert_not_called()

        with patch.object(producto_routes, "db", database):
            aplicado = producto_routes.cambiar_precios_masivo(
                producto_routes.CambioPrecioMasivo(marca="EMTOP", coeficiente=1.1, dry_run=False), ADMIN
            )
        self.assertFalse(aplicado["dry_run"])
        self.assertEqual(database.productos.update_one.call_count, 2)

    def test_masivo_exige_filtro_y_coeficiente(self):
        database = fake_db()
        with patch.object(producto_routes, "db", database):
            for datos in (
                producto_routes.CambioPrecioMasivo(coeficiente=1.1),
                producto_routes.CambioPrecioMasivo(categoria="Herramientas"),
            ):
                with self.subTest(datos=datos), self.assertRaises(HTTPException) as error:
                    producto_routes.cambiar_precios_masivo(datos, ADMIN)
                self.assertEqual(error.exception.status_code, 400)

    def test_migrar_solo_completa_base(self):
        database = fake_db()
        database.productos.count_documents.return_value = 2
        with patch.object(producto_routes, "db", database):
            previa = producto_routes.migrar_precio_base(dry_run=True, _=ADMIN)
        self.assertEqual(previa["pendientes"], 2)
        database.productos.update_one.assert_not_called()
        oid = ObjectId()
        database.productos.find.return_value = [{"_id": oid, "precio": 500.0}]
        with patch.object(producto_routes, "db", database):
            producto_routes.migrar_precio_base(dry_run=False, _=ADMIN)
        self.assertEqual(
            database.productos.update_one.call_args.args,
            ({"_id": oid}, {"$set": {"precio_base": 500.0, "coeficiente": 1.0}}),
        )

    def test_publico_no_ve_base_ni_coeficiente(self):
        producto = {"_id": "x", "codigo": "A", "precio": 1300.0, "precio_base": 1000.0, "coeficiente": 1.3, "stock": 1}
        publico = producto_para_usuario(producto)
        self.assertNotIn("precio_base", publico)
        self.assertNotIn("coeficiente", publico)
        admin = producto_para_usuario(producto, ADMIN)
        self.assertEqual(admin["coeficiente"], 1.3)

    def test_edicion_parcial_y_put_no_pisan_margen(self):
        database = fake_db()
        database.productos.find_one.return_value = None
        database.productos.update_one.return_value = SimpleNamespace(matched_count=1)
        with patch.object(producto_routes, "db", database):
            producto_routes.editar_producto(
                "A1", producto_routes.EdicionProducto(nombre=" Llave ", venta_habilitada=False), ADMIN
            )
        cambios = database.productos.update_one.call_args.args[1]["$set"]
        self.assertEqual(cambios, {"nombre": "Llave", "venta_habilitada": False, "solo_consulta": True})

        from models.producto import Producto
        producto = Producto(codigo="A1", sku="A1", nombre="x", categoria="c", descripcion="", precio=10, stock=0)
        with patch.object(producto_routes, "db", database):
            producto_routes.actualizar_producto("A1", producto, ADMIN)
        guardado = database.productos.update_one.call_args.args[1]["$set"]
        self.assertNotIn("precio_base", guardado)
        self.assertNotIn("coeficiente", guardado)

    def test_rutas_nuevas_registradas(self):
        import main
        paths = main.app.openapi()["paths"]
        for ruta in ("/configuracion/publica", "/configuracion/", "/videos/", "/videos/{video_id}",
                     "/productos/{codigo}/precio", "/productos/precios-masivo", "/productos/precios-migrar"):
            self.assertIn(ruta, paths)


if __name__ == "__main__":
    unittest.main()
