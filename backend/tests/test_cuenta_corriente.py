"""Cuenta corriente por cliente (admin-hoy, 29/12/2026): habilitar por cliente,
checkout, vencimientos, cobranzas parciales (más viejo primero), anulación,
devolución, estado de cuenta (JSON y PDF), WhatsApp, bandeja Hoy y acceso del
cliente sólo a sus datos. Base en memoria: no toca Mongo ni SMTP."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from bson import ObjectId
from fastapi import HTTPException
from fastapi.testclient import TestClient

from tests import test_etapa4 as e4  # configura el entorno y trae utilidades
import main  # noqa: E402
import routes.admin as admin_routes  # noqa: E402
import routes.cuenta_corriente as cc_routes  # noqa: E402
from services import cuenta_corriente_service as ccs, medios_pago_service  # noqa: E402
from services.security_service import obtener_usuario_actual, verificar_admin  # noqa: E402

ADMIN = e4.ADMIN
CLIENTE = e4.CLIENTE


class CuentaCorriente(e4.Base):
    def setUp(self):
        super().setUp()
        self.db = e4.base()  # cliente c@x.com sin cuenta corriente (apagada por defecto)

    def _configurar(self, **kw):
        with patch.object(cc_routes, "db", self.db):
            return cc_routes.configurar_cuenta("c@x.com", cc_routes.ConfiguracionCuenta(**kw), ADMIN)

    def _comprar(self, cantidad=1):
        e4.con_carrito(self.db, cantidad=cantidad)
        return e4.crear_pedido(self.db, "CUENTA_CORRIENTE")["pedido_id"]

    def _cliente(self):
        return self.db.clientes.find_one({"email": "c@x.com"})

    def _pedido(self, pedido_id):
        return self.db.pedidos.find_one({"_id": ObjectId(pedido_id)})

    # --- habilitación -------------------------------------------------

    def test_apagada_por_defecto_aunque_el_medio_general_este_apagado(self):
        codigos = [m["codigo"] for m in medios_pago_service.medios_disponibles(self.db, self._cliente())]
        self.assertNotIn("CUENTA_CORRIENTE", codigos)
        e4.con_carrito(self.db)
        with self.assertRaises(HTTPException) as error:
            e4.crear_pedido(self.db, "CUENTA_CORRIENTE")
        self.assertEqual(error.exception.status_code, 409)
        # Habilitada por cliente: aparece sin tocar el interruptor general.
        self._configurar(habilitada=True, limite_credito=5000, plazo_dias=15, motivo="Cliente de confianza")
        disponibles = medios_pago_service.medios_disponibles(self.db, self._cliente())
        cc = next(m for m in disponibles if m["codigo"] == "CUENTA_CORRIENTE")
        self.assertEqual(cc["disponible"], 5000)

    def test_activar_exige_limite_y_queda_en_auditoria(self):
        with self.assertRaises(HTTPException) as error:
            self._configurar(habilitada=True)
        self.assertEqual(error.exception.status_code, 400)
        self._configurar(habilitada=True, limite_credito=3000, motivo="Alta")
        self._configurar(limite_credito=8000, motivo="Aumento")
        lineas = [l for l in self.db.auditoria.docs if l.get("entidad") == "cuenta_corriente"]
        self.assertEqual(len(lineas), 2)
        self.assertEqual(lineas[1]["antes"], {"limite_credito": 3000.0})
        self.assertEqual(lineas[1]["despues"], {"limite_credito": 8000})
        self.assertEqual(self._cliente()["plazo_cta_cte_dias"] if "plazo_cta_cte_dias" in self._cliente() else 30, 30)

    def test_pausar_bloquea_compras_pero_mantiene_saldo(self):
        self._configurar(habilitada=True, limite_credito=5000)
        self._comprar(2)
        self._configurar(habilitada=False, motivo="Pausa por atraso")
        self.assertEqual(self._cliente()["saldo_cta_cte"], 2000)
        e4.con_carrito(self.db)
        with self.assertRaises(HTTPException):
            e4.crear_pedido(self.db, "CUENTA_CORRIENTE")
        with patch.object(cc_routes, "db", self.db):
            fila = cc_routes.listar_cuentas()["cuentas"][0]
        self.assertEqual(fila["saldo"], 2000)
        self.assertFalse(fila["habilitada"])

    # --- checkout ----------------------------------------------------

    def test_checkout_confirma_a_cuenta_con_vencimiento_y_respeta_disponible(self):
        self._configurar(habilitada=True, limite_credito=2500, plazo_dias=15)
        pedido_id = self._comprar(2)
        pedido = self._pedido(pedido_id)
        self.assertEqual(pedido["estado_pago"], "CUENTA_CORRIENTE")
        self.assertEqual(pedido["cta_cte"]["plazo_dias"], 15)
        self.assertEqual(pedido["cta_cte"]["pendiente"], 2000)
        fecha = pedido["fecha"].replace(tzinfo=timezone.utc)
        self.assertEqual((pedido["cta_cte"]["vencimiento"] - fecha).days, 15)
        self.assertEqual(self._cliente()["saldo_cta_cte"], 2000)
        movimiento = self.db.cta_cte_movimientos.find_one({"tipo": "PEDIDO"})
        self.assertEqual((movimiento["debe"], movimiento["pedido_id"]), (2000, pedido_id))
        # Sólo quedan 500 disponibles: un pedido de 1000 se rechaza en el servidor.
        e4.con_carrito(self.db, cantidad=1)
        with self.assertRaises(HTTPException) as error:
            e4.crear_pedido(self.db, "CUENTA_CORRIENTE")
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(self._cliente()["saldo_cta_cte"], 2000)

    def test_pedido_a_cuenta_va_a_preparar_y_no_a_por_cobrar(self):
        self._configurar(habilitada=True, limite_credito=5000)
        pedido_id = self._comprar()
        with patch.object(admin_routes, "db", self.db):
            grupos = admin_routes.bandeja_hoy(8)["grupos"]
        self.assertIn(pedido_id, [p["_id"] for p in grupos["para_preparar"]["pedidos"]])
        self.assertNotIn(pedido_id, [p["_id"] for p in grupos["por_cobrar"]["pedidos"]])

    # --- cobranzas -----------------------------------------------------

    def test_cobranza_parcial_imputa_al_mas_viejo_primero(self):
        self._configurar(habilitada=True, limite_credito=10000)
        viejo = self._comprar(2)   # 2000
        nuevo = self._comprar(3)   # 3000
        self.db.pedidos.update_one({"_id": ObjectId(viejo)}, {"$set": {"fecha": datetime(2026, 12, 1)}})
        with patch.object(cc_routes, "db", self.db):
            r = cc_routes.cobrar("c@x.com", cc_routes.Cobranza(monto=2500, medio_pago="transferencia",
                                                               referencia="Galicia 99"), ADMIN)
        self.assertEqual([i["pedido_id"] for i in r["imputaciones"]], [viejo, nuevo])
        self.assertEqual(r["imputaciones"][0]["monto"], 2000)
        self.assertEqual(r["imputaciones"][1]["monto"], 500)
        self.assertEqual(r["saldo"], 2500)
        self.assertEqual(self._pedido(viejo)["estado_pago"], "APROBADO")
        self.assertFalse(self._pedido(viejo)["cuenta_corriente_cargada"])
        self.assertEqual(self._pedido(nuevo)["cta_cte"]["pendiente"], 2500)
        self.assertEqual(self._pedido(nuevo)["estado_pago"], "CUENTA_CORRIENTE")
        # Pago de más: queda saldo a favor.
        with patch.object(cc_routes, "db", self.db):
            r = cc_routes.cobrar("c@x.com", cc_routes.Cobranza(monto=3000, medio_pago="EFECTIVO"), ADMIN)
        self.assertEqual(r["a_favor"], 500)
        self.assertEqual(self._cliente()["saldo_cta_cte"], -500)
        self.assertTrue(self.db.auditoria.find_one({"accion": "cobranza"}))

    def test_cobranza_invalida(self):
        self._configurar(habilitada=True, limite_credito=1000)
        with patch.object(cc_routes, "db", self.db), self.assertRaises(HTTPException) as error:
            cc_routes.cobrar("c@x.com", cc_routes.Cobranza(monto=10, medio_pago="BITCOIN"), ADMIN)
        self.assertEqual(error.exception.status_code, 400)

    def test_registrar_pago_del_pedido_acredita_lo_pendiente(self):
        self._configurar(habilitada=True, limite_credito=10000)
        pedido_id = self._comprar(2)
        with patch.object(cc_routes, "db", self.db):
            cc_routes.cobrar("c@x.com", cc_routes.Cobranza(monto=500, medio_pago="EFECTIVO"), ADMIN)
        with patch.object(admin_routes, "db", self.db), patch.object(admin_routes, "crear_factura", return_value=None):
            admin_routes.registrar_pago_manual(pedido_id, admin_routes.RegistrarPago(medio="EFECTIVO", nota="Pagó el resto"), ADMIN)
        self.assertEqual(self._cliente()["saldo_cta_cte"], 0)
        cobranzas = [m for m in self.db.cta_cte_movimientos.docs if m["tipo"] == "COBRANZA"]
        self.assertEqual([m["haber"] for m in cobranzas], [500, 1500])

    # --- anulación y devolución ----------------------------------------

    def test_cancelar_pedido_a_cuenta_acredita(self):
        self._configurar(habilitada=True, limite_credito=10000)
        pedido_id = self._comprar(2)
        with patch.object(admin_routes, "db", self.db), patch.object(admin_routes, "devolver_stock_pedido"):
            admin_routes.cancelar_pedido(pedido_id)
            admin_routes.cancelar_pedido(pedido_id)  # idempotente
        self.assertEqual(self._cliente()["saldo_cta_cte"], 0)
        self.assertEqual(len([m for m in self.db.cta_cte_movimientos.docs if m["tipo"] == "ANULACION"]), 1)

    def test_devolucion_de_pedido_a_cuenta_acredita_en_la_cuenta(self):
        self._configurar(habilitada=True, limite_credito=10000)
        pedido_id = self._comprar(2)
        with patch.object(cc_routes, "db", self.db):
            cc_routes.cobrar("c@x.com", cc_routes.Cobranza(monto=600, medio_pago="EFECTIVO"), ADMIN)
        with patch.object(admin_routes, "db", self.db), patch.object(admin_routes, "devolver_stock_pedido"):
            r = admin_routes.devolver_pedido(pedido_id, admin_routes.DevolverPedido(motivo="Producto fallado"), ADMIN)
            again = admin_routes.devolver_pedido(pedido_id, admin_routes.DevolverPedido(motivo="Producto fallado"), ADMIN)
        self.assertTrue(again.get("ya_devuelto"))
        self.assertEqual(r["estado_pago"], "DEVUELTO")
        self.assertTrue(any("cuenta corriente" in a for a in r["avisos"]))
        # Debía 2000, pagó 600; la devolución acredita 2000: queda 600 a favor.
        self.assertEqual(self._cliente()["saldo_cta_cte"], -600)
        self.assertEqual(len([m for m in self.db.cta_cte_movimientos.docs if m["tipo"] == "DEVOLUCION"]), 1)

    # --- estado de cuenta, vencidos, Hoy ------------------------------------

    def test_estado_de_cuenta_vencidos_pdf_y_whatsapp(self):
        self._configurar(habilitada=True, limite_credito=10000, plazo_dias=10)
        vencido = self._comprar(2)
        self.db.pedidos.update_one({"_id": ObjectId(vencido)}, {"$set": {
            "cta_cte.vencimiento": datetime.now(timezone.utc) - timedelta(days=3)}})
        self._comprar(1)
        self.db.clientes.update_one({"email": "c@x.com"}, {"$set": {"telefono": "0249 15 431-8727"}})
        with patch.object(cc_routes, "db", self.db):
            datos = cc_routes.estado_cuenta_admin("c@x.com")
            pdf = cc_routes.estado_cuenta_admin_pdf("c@x.com")
            wa = cc_routes.enlace_whatsapp("c@x.com")
        self.assertEqual(datos["vencido"], 2000)
        self.assertEqual(datos["por_vencer"], 1000)
        self.assertEqual(datos["saldo"], 3000)
        self.assertEqual(datos["disponible"], 7000)
        self.assertEqual([m["saldo"] for m in datos["movimientos"]], [2000, 3000])
        self.assertTrue(pdf.body.startswith(b"%PDF"))
        self.assertEqual(pdf.media_type, "application/pdf")
        self.assertTrue(wa["url"].startswith("https://wa.me/5492494318727?text="))
        self.assertIn("Vencido", wa["texto"])
        with patch.object(admin_routes, "db", self.db):
            hoy = admin_routes.bandeja_hoy(8)
        self.assertEqual(hoy["cuentas_vencidas_total"], 1)
        self.assertEqual(hoy["cuentas_vencidas"][0]["vencido"], 2000)

    def test_ajuste_con_motivo_queda_en_movimientos(self):
        self._configurar(habilitada=True, limite_credito=1000)
        with patch.object(cc_routes, "db", self.db):
            cc_routes.ajustar("c@x.com", cc_routes.Ajuste(ajuste=250, motivo="Flete cobrado aparte"), ADMIN)
            cc_routes.ajustar("c@x.com", cc_routes.Ajuste(ajuste=-100, motivo="Bonificación acordada"), ADMIN)
            movimientos = cc_routes.estado_cuenta_admin("c@x.com")["movimientos"]
        self.assertEqual([(m["tipo"], m["debe"], m["haber"]) for m in movimientos], [("CARGO", 250, 0), ("AJUSTE", 0, 100)])
        self.assertEqual(self._cliente()["saldo_cta_cte"], 150)

    # --- cliente: sólo sus datos --------------------------------------------

    def test_cliente_ve_solo_su_cuenta(self):
        self._configurar(habilitada=True, limite_credito=5000)
        self._comprar(1)
        self.db.clientes.insert_one({"email": "otro@x.com", "rol": "CLIENTE", "activo": True,
                                     "cuenta_corriente_habilitada": True, "limite_credito": 9999, "saldo_cta_cte": 777})
        main.app.dependency_overrides[obtener_usuario_actual] = lambda: CLIENTE
        try:
            with patch.object(cc_routes, "db", self.db):
                cliente = TestClient(main.app)
                mia = cliente.get("/cuenta-corriente/mia").json()
                pdf = cliente.get("/cuenta-corriente/mia/pdf")
                ajena = cliente.get("/cuenta-corriente/admin/cliente/otro@x.com")
        finally:
            main.app.dependency_overrides.pop(obtener_usuario_actual, None)
        self.assertTrue(mia["tiene_cuenta"])
        self.assertEqual(mia["email"], "c@x.com")
        self.assertEqual(mia["limite_credito"], 5000)
        self.assertEqual(mia["saldo"], 1000)
        self.assertEqual(len(mia["movimientos"]), 1)
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertIn(ajena.status_code, (401, 403))

    def test_cliente_sin_cuenta(self):
        main.app.dependency_overrides[obtener_usuario_actual] = lambda: CLIENTE
        try:
            with patch.object(cc_routes, "db", self.db):
                r = TestClient(main.app)
                self.assertEqual(r.get("/cuenta-corriente/mia").json(), {"tiene_cuenta": False})
                self.assertEqual(r.get("/cuenta-corriente/mia/pdf").status_code, 404)
        finally:
            main.app.dependency_overrides.pop(obtener_usuario_actual, None)

    def test_admin_por_http(self):
        self._configurar(habilitada=True, limite_credito=5000)
        main.app.dependency_overrides[verificar_admin] = lambda: ADMIN
        try:
            with patch.object(cc_routes, "db", self.db):
                r = TestClient(main.app).get("/cuenta-corriente/admin/cuentas")
        finally:
            main.app.dependency_overrides.pop(verificar_admin, None)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["totales"]["habilitadas"], 1)


class Imputacion(unittest.TestCase):
    def test_imputar_reparte_y_deja_sobrante(self):
        pendientes = [{"_id": "a", "_pendiente": 100.0}, {"_id": "b", "_pendiente": 50.0}]
        imputaciones, sobrante = ccs.imputar(pendientes, 120)
        self.assertEqual([(i["pedido_id"], i["monto"], i["queda"]) for i in imputaciones], [("a", 100, 0), ("b", 20, 30)])
        self.assertEqual(sobrante, 0)
        self.assertEqual(ccs.imputar(pendientes, 200)[1], 50)

    def test_numero_whatsapp(self):
        self.assertEqual(cc_routes.numero_whatsapp("0249 15 431-8727"), "5492494318727")
        self.assertEqual(cc_routes.numero_whatsapp(""), "")


if __name__ == "__main__":
    unittest.main()
