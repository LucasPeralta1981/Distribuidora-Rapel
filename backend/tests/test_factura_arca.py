"""Factura electrónica ARCA (WSAA + WSFEv1) con el web service simulado.

No se conecta a ARCA ni a Mongo: ``enviar_soap`` se reemplaza por un falso que
responde como WSAA/WSFEv1 y la base es tests/memoria_db.py. El certificado es
uno autofirmado generado en la prueba.
"""

import base64
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault(
    "MONGO_URI", "mongodb://127.0.0.1:27017/?connectTimeoutMS=100&serverSelectionTimeoutMS=100"
)
os.environ.setdefault("MONGO_DB_NAME", "rapel_test_unit")
os.environ.setdefault("JWT_SECRET", "backend-tests-only-jwt-secret")

from bson import ObjectId  # noqa: E402
from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402
from fastapi import HTTPException  # noqa: E402

import main  # noqa: E402,F401
import routes.facturas as facturas_routes  # noqa: E402
from services import arca_service, factura_electronica_service, factura_service  # noqa: E402
from tests.memoria_db import BaseMemoria  # noqa: E402

CUIT_EMISOR = "20111111112"
CUIT_CLIENTE = "30712345671"  # CUIT válido (dígito verificador correcto)
ADMIN = {"email": "admin@rapel.com", "rol": "ADMIN"}


def _certificado(cuit=CUIT_EMISOR):
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sujeto = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "AR"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "RAPEL"),
        x509.NameAttribute(NameOID.COMMON_NAME, "rapel"),
        x509.NameAttribute(NameOID.SERIAL_NUMBER, f"CUIT {cuit}"),
    ])
    ahora = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder().subject_name(sujeto).issuer_name(sujeto)
        .public_key(clave.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(ahora - timedelta(days=1)).not_valid_after(ahora + timedelta(days=365))
        .sign(clave, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    key_pem = clave.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    return cert_pem, key_pem


CERT_PEM, KEY_PEM = _certificado()


def entorno(condicion="RESPONSABLE_INSCRIPTO", **extra):
    datos = {
        "ARCA_CUIT": "20-11111111-2",
        "ARCA_CERT": CERT_PEM,
        "ARCA_KEY": KEY_PEM,
        "ARCA_PTO_VTA": "3",
        "ARCA_CONDICION_IVA": condicion,
        "ARCA_PRODUCCION": "false",
        "ARCA_RAZON_SOCIAL": "RAPEL de Lucas Peralta",
        "ARCA_DOMICILIO": "Los Crespones 2848, Tandil",
    }
    datos.update(extra)
    return datos


SIN_ARCA = {k: "" for k in ("ARCA_CUIT", "ARCA_CERT", "ARCA_KEY", "ARCA_PTO_VTA", "ARCA_CONDICION_IVA",
                             "ARCA_PRODUCCION")}


# ------------------------------------------------------------------
# Web service falso
# ------------------------------------------------------------------

def _sobre(cuerpo):
    return ('<?xml version="1.0" encoding="utf-8"?><soap:Envelope '
            'xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
            f'{cuerpo}</soap:Body></soap:Envelope>')


def resp_login(vence=None):
    vence = vence or (datetime.now(arca_service.ZONA_AR) + timedelta(hours=12)).isoformat()
    ticket = ('<?xml version="1.0" encoding="UTF-8"?><loginTicketResponse version="1.0"><header>'
              f'<expirationTime>{vence}</expirationTime></header><credentials><token>TOKEN123</token>'
              '<sign>SIGN456</sign></credentials></loginTicketResponse>')
    escapado = ticket.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return _sobre(f'<loginCmsResponse xmlns="http://wsaa.view.sua.dvadac.desein.afip.gov">'
                  f'<loginCmsReturn>{escapado}</loginCmsReturn></loginCmsResponse>')


def resp_ultimo(numero):
    return _sobre('<FECompUltimoAutorizadoResponse xmlns="http://ar.gov.afip.dif.FEV1/">'
                  f'<FECompUltimoAutorizadoResult><PtoVta>3</PtoVta><CbteTipo>6</CbteTipo>'
                  f'<CbteNro>{numero}</CbteNro></FECompUltimoAutorizadoResult></FECompUltimoAutorizadoResponse>')


def resp_cae(numero, resultado="A", cae="76123456789012", obs="", err=""):
    det_cae = f"<CAE>{cae}</CAE><CAEFchVto>20270108</CAEFchVto>" if resultado == "A" else "<CAE></CAE>"
    return _sobre(
        '<FECAESolicitarResponse xmlns="http://ar.gov.afip.dif.FEV1/"><FECAESolicitarResult>'
        f'<FeCabResp><Cuit>{CUIT_EMISOR}</Cuit><PtoVta>3</PtoVta><Resultado>{resultado}</Resultado></FeCabResp>'
        '<FeDetResp><FECAEDetResponse><Concepto>1</Concepto><DocTipo>99</DocTipo><DocNro>0</DocNro>'
        f'<CbteDesde>{numero}</CbteDesde><CbteHasta>{numero}</CbteHasta><Resultado>{resultado}</Resultado>'
        f'{obs}<CbteFch>20261229</CbteFch>{det_cae}</FECAEDetResponse></FeDetResp>{err}'
        '</FECAESolicitarResult></FECAESolicitarResponse>'
    )


def resp_consulta(numero=None, total="484.00"):
    if numero is None:
        return _sobre('<FECompConsultarResponse xmlns="http://ar.gov.afip.dif.FEV1/"><FECompConsultarResult>'
                      '<Errors><Err><Code>602</Code><Msg>No existen datos</Msg></Err></Errors>'
                      '</FECompConsultarResult></FECompConsultarResponse>')
    return _sobre(
        '<FECompConsultarResponse xmlns="http://ar.gov.afip.dif.FEV1/"><FECompConsultarResult><ResultGet>'
        f'<Concepto>1</Concepto><DocTipo>99</DocTipo><DocNro>0</DocNro><CbteDesde>{numero}</CbteDesde>'
        f'<CbteHasta>{numero}</CbteHasta><CbteFch>20261229</CbteFch><ImpTotal>{total}</ImpTotal>'
        '<Resultado>A</Resultado><CodAutorizacion>76999999999999</CodAutorizacion><EmisionTipo>CAE</EmisionTipo>'
        '<FchVto>20270108</FchVto><PtoVta>3</PtoVta><CbteTipo>6</CbteTipo>'
        '</ResultGet></FECompConsultarResult></FECompConsultarResponse>'
    )


class WSFalso:
    """Reemplaza arca_service.enviar_soap. ``respuestas`` por método: lista (se consume) o callable."""

    def __init__(self, **respuestas):
        self.respuestas = {"login": [resp_login()], **respuestas}
        self.llamadas = []

    def __call__(self, url, accion, sobre, timeout=30):
        metodo = accion.rsplit("/", 1)[-1] if accion else "login"
        self.llamadas.append((metodo, url, sobre))
        respuesta = self.respuestas.get(metodo)
        if respuesta is None:
            raise AssertionError(f"llamada inesperada a {metodo}")
        if callable(respuesta):
            return respuesta(sobre)
        valor = respuesta.pop(0) if len(respuesta) > 1 else respuesta[0]
        if isinstance(valor, Exception):
            raise valor
        return valor

    def metodos(self):
        return [m for m, _, _ in self.llamadas]

    def sobre(self, metodo, indice=-1):
        return [s for m, _, s in self.llamadas if m == metodo][indice]


class BaseArca(unittest.TestCase):
    def setUp(self):
        arca_service._tickets_memoria.clear()
        self.db = BaseMemoria()
        self.pedido_id = str(self.db.pedidos.insert_one({
            "cliente_email": "maru@example.com", "estado": "PAGADO", "estado_pago": "APROBADO",
            "subtotal": 484, "descuento": 0, "iva": 84, "iva_incluido": True, "total": 484,
            "items": [{"codigo": "EMHY1A16", "nombre": "Balde de engrase", "precio": 484,
                       "precio_unitario": 484, "cantidad": 1, "subtotal": 484}],
        }).inserted_id)
        self.parches = [
            patch.object(factura_electronica_service, "db", self.db),
            patch.object(factura_service, "db", self.db),
            patch.object(facturas_routes, "db", self.db),
        ]
        for parche in self.parches:
            parche.start()

    def tearDown(self):
        for parche in self.parches:
            parche.stop()

    def emitir(self, ws, receptor=None, env=None):
        receptor = receptor or {"condicion_iva_receptor": "CONSUMIDOR_FINAL", "doc_tipo": "SIN_IDENTIFICAR"}
        with patch.dict(os.environ, env or entorno()), patch.object(arca_service, "enviar_soap", ws):
            return factura_electronica_service.emitir(self.pedido_id, receptor, ADMIN)

    def pedido(self):
        return self.db.pedidos.find_one({"_id": ObjectId(self.pedido_id)})


# ------------------------------------------------------------------
# Configuración
# ------------------------------------------------------------------

class ConfiguracionArca(unittest.TestCase):
    def test_sin_certificado_queda_apagado(self):
        with patch.dict(os.environ, SIN_ARCA):
            estado = arca_service.estado_publico()
            self.assertFalse(estado["configurado"])
            self.assertEqual(estado["mensaje"], "Falta configurar ARCA")
            self.assertEqual(set(estado["faltan"]), {"ARCA_CUIT", "ARCA_CERT", "ARCA_KEY", "ARCA_PTO_VTA",
                                                     "ARCA_CONDICION_IVA"})
            self.assertEqual(facturas_routes.estado_arca(ADMIN)["mensaje"], "Falta configurar ARCA")
            self.assertEqual(estado["ambiente"], "HOMOLOGACION")

    def test_emitir_sin_configurar_responde_503(self):
        db = BaseMemoria()
        pid = str(db.pedidos.insert_one({"estado_pago": "APROBADO", "total": 10}).inserted_id)
        llamadas = []
        with patch.dict(os.environ, SIN_ARCA), patch.object(factura_electronica_service, "db", db), \
                patch.object(arca_service, "enviar_soap", lambda *a, **k: llamadas.append(a)):
            with self.assertRaises(HTTPException) as ctx:
                facturas_routes.emitir_factura_arca(pid, facturas_routes.EmitirFacturaArca(), ADMIN)
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(ctx.exception.detail, "Falta configurar ARCA")
        self.assertEqual(llamadas, [])

    def test_certificado_como_pem_ruta_o_base64(self):
        with tempfile.NamedTemporaryFile("w", suffix=".crt", delete=False) as archivo:
            archivo.write(CERT_PEM)
        try:
            for valor in (CERT_PEM, archivo.name, base64.b64encode(CERT_PEM.encode()).decode(),
                          CERT_PEM.replace("\n", "\\n")):
                config = arca_service.leer_configuracion(entorno(ARCA_CERT=valor))
                self.assertTrue(config["configurado"], config["problemas"])
        finally:
            os.unlink(archivo.name)
        estado = arca_service.estado_publico(arca_service.leer_configuracion(entorno()))
        self.assertNotIn("_clave", estado)
        self.assertNotIn("BEGIN", json.dumps(estado, default=str))

    def test_detecta_clave_ajena_cuit_distinto_y_datos_invalidos(self):
        _, otra_clave = _certificado()
        config = arca_service.leer_configuracion(entorno(ARCA_KEY=otra_clave))
        self.assertFalse(config["configurado"])
        self.assertTrue(any("no corresponde" in p for p in config["problemas"]))

        config = arca_service.leer_configuracion(entorno(ARCA_CUIT="30712345671"))
        self.assertFalse(config["configurado"])
        self.assertTrue(any("CUIT configurado" in p for p in config["problemas"]))

        config = arca_service.leer_configuracion(entorno(ARCA_CONDICION_IVA="OTRA", ARCA_PTO_VTA="0"))
        self.assertFalse(config["configurado"])
        self.assertEqual(len(config["problemas"]), 2)

    def test_produccion_por_variable(self):
        self.assertTrue(arca_service.leer_configuracion(entorno(ARCA_PRODUCCION="true"))["produccion"])
        self.assertFalse(arca_service.leer_configuracion(entorno(ARCA_PRODUCCION=""))["produccion"])
        self.assertIn("wswhomo", arca_service.URLS[False]["wsfe"])
        self.assertIn("servicios1", arca_service.URLS[True]["wsfe"])


# ------------------------------------------------------------------
# Reglas
# ------------------------------------------------------------------

class ReglasComprobante(unittest.TestCase):
    def test_letra_segun_emisor_y_cliente(self):
        t = arca_service.tipo_comprobante
        self.assertEqual(t("RESPONSABLE_INSCRIPTO", "RESPONSABLE_INSCRIPTO"), "A")
        self.assertEqual(t("RESPONSABLE_INSCRIPTO", "MONOTRIBUTO"), "A")
        self.assertEqual(t("RESPONSABLE_INSCRIPTO", "CONSUMIDOR_FINAL"), "B")
        self.assertEqual(t("RESPONSABLE_INSCRIPTO", "EXENTO"), "B")
        for receptor in ("RESPONSABLE_INSCRIPTO", "CONSUMIDOR_FINAL", "EXENTO"):
            self.assertEqual(t("MONOTRIBUTO", receptor), "C")
            self.assertEqual(t("EXENTO", receptor), "C")

    def test_importes_cierran_con_el_total(self):
        imp = arca_service.calcular_importes(1210, "A")
        self.assertEqual((str(imp["neto"]), str(imp["iva"])), ("1000.00", "210.00"))
        for total in (484, 999.99, 0.01 * 12345, 31325.27):
            imp = arca_service.calcular_importes(total, "B")
            self.assertEqual(imp["neto"] + imp["iva"], imp["total"])
        imp = arca_service.calcular_importes(484, "C")
        self.assertEqual((str(imp["neto"]), str(imp["iva"])), ("484.00", "0.00"))
        with self.assertRaises(arca_service.ArcaDatosInvalidos):
            arca_service.calcular_importes(0, "B")

    def test_validar_receptor(self):
        v = arca_service.validar_receptor
        self.assertEqual(v("B", 99, "", "CONSUMIDOR_FINAL"), "0")
        self.assertEqual(v("A", 80, "30-71234567-1", "RESPONSABLE_INSCRIPTO"), CUIT_CLIENTE)
        self.assertEqual(v("B", 96, "28.123.456", "CONSUMIDOR_FINAL"), "28123456")
        for args in [("A", 96, "28123456", "RESPONSABLE_INSCRIPTO"),   # A sin CUIT
                     ("A", 80, "30712345675", "RESPONSABLE_INSCRIPTO"),  # dígito verificador
                     ("B", 99, "", "EXENTO"),                             # exento sin identificar
                     ("B", 96, "123", "CONSUMIDOR_FINAL")]:               # DNI corto
            with self.assertRaises(arca_service.ArcaDatosInvalidos):
                v(*args)

    def test_qr_segun_especificacion(self):
        url = arca_service.url_qr(fecha="20261229", cuit=CUIT_EMISOR, pto_vta=3, cbte_tipo=6, numero=23,
                                  total=484, doc_tipo=99, doc_nro="0", cae="76123456789012")
        self.assertTrue(url.startswith("https://www.afip.gob.ar/fe/qr/?p="))
        datos = json.loads(base64.b64decode(parse_qs(urlparse(url).query)["p"][0]))
        self.assertEqual(datos, {"ver": 1, "fecha": "2026-12-29", "cuit": 20111111112, "ptoVta": 3,
                                 "tipoCmp": 6, "nroCmp": 23, "importe": 484.0, "moneda": "PES", "ctz": 1,
                                 "tipoDocRec": 99, "nroDocRec": 0, "tipoCodAut": "E",
                                 "codAut": 76123456789012})


# ------------------------------------------------------------------
# WSAA
# ------------------------------------------------------------------

class LoginWsaa(unittest.TestCase):
    def setUp(self):
        arca_service._tickets_memoria.clear()

    def test_tra_firmado_en_cms(self):
        config = arca_service.leer_configuracion(entorno())
        tra = arca_service.armar_tra("wsfe")
        self.assertIn("<service>wsfe</service>", tra)
        cms = base64.b64decode(arca_service.firmar_tra(tra, config["_certificado"], config["_clave"]))
        self.assertIn(tra.encode(), cms)  # el TRA va adentro (no "detached")
        from cryptography.hazmat.primitives.serialization import pkcs7
        certs = pkcs7.load_der_pkcs7_certificates(cms)
        self.assertEqual(certs[0], config["_certificado"])

    def test_ticket_se_reutiliza_y_se_guarda(self):
        db = BaseMemoria()
        ws = WSFalso()
        config = arca_service.leer_configuracion(entorno())
        with patch.object(arca_service, "enviar_soap", ws):
            t1 = arca_service.obtener_ticket(config, db)
            t2 = arca_service.obtener_ticket(config, db)
        self.assertEqual((t1["token"], t1["sign"]), ("TOKEN123", "SIGN456"))
        self.assertEqual(t1, t2)
        self.assertEqual(ws.metodos(), ["login"])
        self.assertIn("wsaahomo", ws.llamadas[0][1])
        # Otra instancia (memoria vacía) lo toma de la base, sin volver a WSAA.
        arca_service._tickets_memoria.clear()
        with patch.object(arca_service, "enviar_soap", ws):
            self.assertEqual(arca_service.obtener_ticket(config, db)["token"], "TOKEN123")
        self.assertEqual(ws.metodos(), ["login"])

    def test_ticket_por_vencer_se_renueva(self):
        db = BaseMemoria()
        vencido = (datetime.now(arca_service.ZONA_AR) + timedelta(minutes=5)).isoformat()
        ws = WSFalso(login=[resp_login(vencido), resp_login()])
        config = arca_service.leer_configuracion(entorno())
        with patch.object(arca_service, "enviar_soap", ws):
            arca_service.obtener_ticket(config, db)
            arca_service.obtener_ticket(config, db)
        self.assertEqual(ws.metodos(), ["login", "login"])

    def test_error_de_wsaa(self):
        falla = _sobre("<soapenv:Fault xmlns:soapenv='http://schemas.xmlsoap.org/soap/envelope/'>"
                       "<faultcode>ns1:cms.cert.untrusted</faultcode>"
                       "<faultstring>Certificado no emitido por AC de confianza</faultstring></soapenv:Fault>")
        ws = WSFalso(login=[falla])
        with patch.object(arca_service, "enviar_soap", ws):
            with self.assertRaises(arca_service.ArcaError) as ctx:
                arca_service.obtener_ticket(arca_service.leer_configuracion(entorno()))
        self.assertIn("AC de confianza", ctx.exception.mensaje)


# ------------------------------------------------------------------
# Emisión
# ------------------------------------------------------------------

class EmisionFactura(BaseArca):
    def test_factura_b_consumidor_final(self):
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(22)], FECAESolicitar=[resp_cae(23)])
        resultado = self.emitir(ws)
        factura = resultado["factura"]
        self.assertFalse(resultado["ya_emitida"])
        self.assertEqual(ws.metodos(), ["login", "FECompUltimoAutorizado", "FECAESolicitar"])
        self.assertEqual((factura["letra"], factura["cbte_tipo"]), ("B", 6))
        self.assertEqual(factura["numero_fiscal"], "00003-00000023")
        self.assertEqual((factura["cae"], factura["cae_vencimiento"]), ("76123456789012", "20270108"))
        fiscales = factura["importes_fiscales"]
        self.assertEqual({k: fiscales[k] for k in ("total", "neto", "iva", "alicuota")},
                         {"total": 484.0, "neto": 400.0, "iva": 84.0, "alicuota": 21})
        self.assertEqual(fiscales["alicuotas"], [{"alicuota": 21.0, "id": 5, "base": 400.0, "iva": 84.0,
                                                  "total": 484.0}])
        self.assertEqual(factura["ambiente"], "HOMOLOGACION")
        self.assertFalse(factura["valida_fiscal"])
        sobre = ws.sobre("FECAESolicitar")
        for fragmento in ("<ar:CbteTipo>6</ar:CbteTipo>", "<ar:PtoVta>3</ar:PtoVta>", "<ar:DocTipo>99</ar:DocTipo>",
                          "<ar:CbteDesde>23</ar:CbteDesde>", "<ar:ImpTotal>484.00</ar:ImpTotal>",
                          "<ar:ImpNeto>400.00</ar:ImpNeto>", "<ar:ImpIVA>84.00</ar:ImpIVA>",
                          "<ar:CondicionIVAReceptorId>5</ar:CondicionIVAReceptorId>",
                          "<ar:Id>5</ar:Id><ar:BaseImp>400.00</ar:BaseImp><ar:Importe>84.00</ar:Importe>",
                          "<ar:Token>TOKEN123</ar:Token>", f"<ar:Cuit>{CUIT_EMISOR}</ar:Cuit>"):
            self.assertIn(fragmento, sobre)
        # Guardado en la factura del pedido y resumen en el pedido.
        guardada = self.db.facturas.find_one({"pedido_id": self.pedido_id})
        self.assertEqual(guardada["cae"], "76123456789012")
        self.assertTrue(guardada["numero"] >= 1)  # el comprobante interno sigue numerado
        arca = self.pedido()["arca"]
        self.assertEqual((arca["estado"], arca["numero_fiscal"], arca["letra"]), ("EMITIDA", "00003-00000023", "B"))
        auditoria = self.db.auditoria.find_one({"accion": "emitir_arca"})
        self.assertEqual(auditoria["referencia"], self.pedido_id)
        self.assertTrue(auditoria["sensible"])

    def test_segunda_vez_devuelve_la_misma_sin_llamar_a_arca(self):
        self.emitir(WSFalso(FECompUltimoAutorizado=[resp_ultimo(0)], FECAESolicitar=[resp_cae(1)]))
        ws = WSFalso()
        resultado = self.emitir(ws)
        self.assertTrue(resultado["ya_emitida"])
        self.assertEqual(resultado["factura"]["numero_fiscal"], "00003-00000001")
        self.assertEqual(ws.metodos(), [])

    def test_factura_a_a_responsable_inscripto(self):
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(7)], FECAESolicitar=[resp_cae(8)])
        receptor = {"condicion_iva_receptor": "RESPONSABLE_INSCRIPTO", "doc_tipo": "CUIT",
                    "doc_nro": "30-71234567-1", "nombre": "Taller SA"}
        self.db.clientes.insert_one({"email": "maru@example.com", "tipo": "B2B"})
        factura = self.emitir(ws, receptor)["factura"]
        self.assertEqual((factura["letra"], factura["cbte_tipo"]), ("A", 1))
        sobre = ws.sobre("FECAESolicitar")
        self.assertIn("<ar:DocTipo>80</ar:DocTipo><ar:DocNro>30712345671</ar:DocNro>", sobre)
        self.assertIn("<ar:CondicionIVAReceptorId>1</ar:CondicionIVAReceptorId>", sobre)
        self.assertEqual(factura["receptor"]["nombre"], "Taller SA")
        # Queda recordada la condición del cliente para la próxima.
        self.assertEqual(self.db.clientes.find_one({"email": "maru@example.com"})["condicion_iva"],
                         "RESPONSABLE_INSCRIPTO")

    def test_factura_a_sin_cuit_no_llama_a_arca(self):
        ws = WSFalso()
        with self.assertRaises(arca_service.ArcaDatosInvalidos):
            self.emitir(ws, {"condicion_iva_receptor": "RESPONSABLE_INSCRIPTO", "doc_tipo": "DNI",
                             "doc_nro": "28123456"})
        self.assertEqual(ws.metodos(), [])
        self.assertNotIn("arca", self.pedido())

    def test_monotributista_emite_c_sin_iva(self):
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(0)], FECAESolicitar=[resp_cae(1)])
        factura = self.emitir(ws, env=entorno("MONOTRIBUTO"))["factura"]
        self.assertEqual((factura["letra"], factura["cbte_tipo"]), ("C", 11))
        sobre = ws.sobre("FECAESolicitar")
        self.assertIn("<ar:ImpNeto>484.00</ar:ImpNeto>", sobre)
        self.assertIn("<ar:ImpIVA>0.00</ar:ImpIVA>", sobre)
        self.assertNotIn("<ar:Iva>", sobre)

    def test_produccion_usa_urls_de_produccion(self):
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(0)], FECAESolicitar=[resp_cae(1)])
        factura = self.emitir(ws, env=entorno(ARCA_PRODUCCION="true"))["factura"]
        self.assertTrue(factura["valida_fiscal"])
        self.assertEqual(factura["ambiente"], "PRODUCCION")
        self.assertIn("wsaa.afip.gov.ar", ws.llamadas[0][1])
        self.assertIn("servicios1.afip.gov.ar", ws.llamadas[-1][1])

    def test_rechazo_de_arca(self):
        obs = "<Observaciones><Obs><Code>10015</Code><Msg>DocNro invalido</Msg></Obs></Observaciones>"
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(4)], FECAESolicitar=[resp_cae(5, "R", obs=obs)])
        with patch.dict(os.environ, entorno()), patch.object(arca_service, "enviar_soap", ws):
            with self.assertRaises(HTTPException) as ctx:
                facturas_routes.emitir_factura_arca(self.pedido_id, facturas_routes.EmitirFacturaArca(), ADMIN)
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertIn("10015", ctx.exception.detail)
        self.assertIsNone(factura_electronica_service.factura_emitida(self.pedido_id))
        arca = self.pedido()["arca"]
        self.assertEqual(arca["estado"], "ERROR")
        self.assertIn("DocNro invalido", arca["error"])

    def test_reintenta_si_el_numero_ya_se_uso(self):
        err = "<Errors><Err><Code>10016</Code><Msg>El numero no es el proximo</Msg></Err></Errors>"
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(4), resp_ultimo(5)],
                     FECAESolicitar=[resp_cae(5, "R", err=err), resp_cae(6)])
        factura = self.emitir(ws)["factura"]
        self.assertEqual(factura["numero_comprobante"], 6)
        self.assertEqual(ws.metodos().count("FECAESolicitar"), 2)

    def test_sin_respuesta_queda_para_verificar_y_no_duplica(self):
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(9)],
                     FECAESolicitar=[arca_service.ArcaSinRespuesta("timeout")])
        with self.assertRaises(arca_service.ArcaSinRespuesta):
            self.emitir(ws)
        arca = self.pedido()["arca"]
        self.assertEqual(arca["estado"], "VERIFICAR")
        self.assertEqual(arca["pendiente"]["numero"], 10)
        # Al reintentar, ARCA confirma que el 10 quedó autorizado: se recupera, no se pide otro CAE.
        ws2 = WSFalso(FECompConsultar=[resp_consulta(10)])
        resultado = self.emitir(ws2)
        self.assertTrue(resultado["recuperada"])
        self.assertEqual(resultado["factura"]["numero_fiscal"], "00003-00000010")
        self.assertEqual(resultado["factura"]["cae"], "76999999999999")
        self.assertNotIn("FECAESolicitar", ws2.metodos())
        self.assertEqual(self.pedido()["arca"]["estado"], "EMITIDA")
        self.assertIsNone(self.pedido()["arca"]["pendiente"])

    def test_sin_respuesta_y_no_autorizada_pide_numero_nuevo(self):
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)}, {"$set": {"arca": {
            "estado": "VERIFICAR", "pendiente": {"cbte_tipo": 6, "pto_vta": 3, "numero": 10, "total": 484.0,
                                                 "doc_tipo": 99, "doc_nro": "0"}}}})
        ws = WSFalso(FECompConsultar=[resp_consulta(None)], FECompUltimoAutorizado=[resp_ultimo(9)],
                     FECAESolicitar=[resp_cae(10)])
        resultado = self.emitir(ws)
        self.assertFalse(resultado["recuperada"])
        self.assertEqual(ws.metodos(), ["login", "FECompConsultar", "FECompUltimoAutorizado", "FECAESolicitar"])

    def test_solo_pedidos_pagados(self):
        for cambios in ({"estado_pago": "PENDIENTE", "estado": "PENDIENTE"},
                        {"estado_pago": "APROBADO", "estado": "CANCELADO"}):
            self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)}, {"$set": cambios})
            with patch.dict(os.environ, entorno()), patch.object(arca_service, "enviar_soap", WSFalso()):
                with self.assertRaises(HTTPException) as ctx:
                    facturas_routes.emitir_factura_arca(self.pedido_id, facturas_routes.EmitirFacturaArca(), ADMIN)
            self.assertEqual(ctx.exception.status_code, 409)
        with patch.dict(os.environ, entorno()):
            with self.assertRaises(HTTPException) as ctx:
                facturas_routes.emitir_factura_arca(str(ObjectId()), facturas_routes.EmitirFacturaArca(), ADMIN)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_no_emite_dos_veces_a_la_vez(self):
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)},
                                   {"$set": {"arca": {"estado": "EMITIENDO", "desde": datetime.now()}}})
        ws = WSFalso()
        with self.assertRaises(factura_electronica_service.EmisionEnCurso):
            self.emitir(ws)
        self.assertEqual(ws.metodos(), [])
        # Un bloqueo viejo (proceso caído) no traba para siempre.
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)},
                                   {"$set": {"arca.desde": datetime.now() - timedelta(minutes=5)}})
        ws = WSFalso(FECompUltimoAutorizado=[resp_ultimo(0)], FECAESolicitar=[resp_cae(1)])
        self.assertEqual(self.emitir(ws)["factura"]["numero_comprobante"], 1)


# ------------------------------------------------------------------
# Previa, sugerencias y PDF
# ------------------------------------------------------------------

class PreviaYPdf(BaseArca):
    def test_previa_sin_configurar(self):
        with patch.dict(os.environ, SIN_ARCA):
            datos = facturas_routes.previa_factura_arca(self.pedido_id, ADMIN)
        self.assertEqual(datos["arca"]["mensaje"], "Falta configurar ARCA")
        self.assertTrue(datos["facturable"])
        self.assertNotIn("letra", datos)

    def test_previa_configurada_sugiere_datos_del_pedido(self):
        self.db.pedidos.update_one({"_id": ObjectId(self.pedido_id)}, {"$set": {
            "dni_cuit": "30-71234567-1", "nombre_facturacion": "Taller SA", "direccion_facturacion": "Tandil"}})
        self.db.clientes.insert_one({"email": "maru@example.com", "tipo": "B2B"})
        with patch.dict(os.environ, entorno()):
            datos = facturas_routes.previa_factura_arca(self.pedido_id, ADMIN)
        self.assertEqual(datos["receptor"], {"condicion_iva_receptor": "RESPONSABLE_INSCRIPTO", "doc_tipo": "CUIT",
                                             "doc_nro": CUIT_CLIENTE, "nombre": "Taller SA", "domicilio": "Tandil"})
        self.assertEqual(datos["letra"], "A")
        self.assertEqual(datos["importes"]["neto"], 400.0)

    def test_sugerencia_dni_y_sin_datos(self):
        s = factura_electronica_service.receptor_sugerido
        self.assertEqual(s({"dni_cuit": "28.123.456"}, {})["doc_tipo"], "DNI")
        vacio = s({}, {})
        self.assertEqual((vacio["doc_tipo"], vacio["condicion_iva_receptor"]), ("SIN_IDENTIFICAR", "CONSUMIDOR_FINAL"))

    def test_pdf_con_cae_y_qr(self):
        self.emitir(WSFalso(FECompUltimoAutorizado=[resp_ultimo(22)], FECAESolicitar=[resp_cae(23)]))
        respuesta = facturas_routes.descargar_pdf(self.pedido_id, ADMIN)
        self.assertEqual(respuesta.media_type, "application/pdf")
        self.assertTrue(respuesta.body.startswith(b"%PDF"))
        self.assertIn("factura_B_00003-00000023.pdf", respuesta.headers["content-disposition"])

    def test_pdf_factura_a_y_c(self):
        from services.pdf_service import generar_factura_electronica_pdf
        pedido = self.pedido()
        for letra, tipo in (("A", 1), ("C", 11)):
            factura = {"letra": letra, "cbte_tipo": tipo, "numero_fiscal": "00003-00000001", "cae": "1",
                       "cae_vencimiento": "20270108", "fecha_comprobante": "20261229", "ambiente": "PRODUCCION",
                       "pedido_id": self.pedido_id, "qr_url": "https://www.afip.gob.ar/fe/qr/?p=e30=",
                       "emisor": {"razon_social": "RAPEL"}, "receptor": {"doc_tipo": 80, "doc_nro": CUIT_CLIENTE},
                       "importes_fiscales": {"total": 484, "neto": 400, "iva": 84}}
            self.assertTrue(generar_factura_electronica_pdf(factura, pedido).startswith(b"%PDF"))

    def test_pdf_muchos_renglones_pagina_y_lleva_logo(self):
        from services import pdf_service
        self.assertTrue(os.path.exists(pdf_service.RUTA_LOGO))
        items = [{"codigo": f"C{i}", "nombre": "Producto de prueba " * (1 + i % 4), "cantidad": 1,
                  "precio": 121, "subtotal": 121} for i in range(80)]
        factura = {"letra": "A", "cbte_tipo": 1, "numero_fiscal": "00003-00000001", "cae": "1",
                   "cae_vencimiento": "20270108", "fecha_comprobante": "20261229", "ambiente": "HOMOLOGACION",
                   "pedido_id": self.pedido_id, "qr_url": "https://www.afip.gob.ar/fe/qr/?p=e30=",
                   "emisor": {"razon_social": "PERALTA LUCAS EMILIANO", "nombre_fantasia": "R.A.P.E.L"},
                   "receptor": {"doc_tipo": 80, "doc_nro": CUIT_CLIENTE},
                   "importes_fiscales": {"total": 9680, "neto": 8000, "iva": 1680}}
        pdf = pdf_service.generar_factura_electronica_pdf(factura, {"items": items})
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreaterEqual(pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page "), 3)
        self.assertIn(b"/Subtype /Image", pdf)

    def test_pdf_interno_sin_cae_sigue_igual(self):
        factura_service.crear_factura(self.pedido_id)
        respuesta = facturas_routes.descargar_pdf(self.pedido_id, ADMIN)
        self.assertRegex(respuesta.headers["content-disposition"], r"factura_\d+\.pdf")


if __name__ == "__main__":
    unittest.main()
