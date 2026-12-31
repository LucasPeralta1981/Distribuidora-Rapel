"""Factura electrónica ARCA (ex AFIP): WSAA (login con certificado) y WSFEv1.

Todo se configura por variables de entorno. Sin certificado, clave, CUIT,
punto de venta y condición frente al IVA del emisor queda APAGADO y el panel
muestra "Falta configurar ARCA".

    ARCA_CUIT            CUIT del emisor (11 dígitos, con o sin guiones)
    ARCA_CERT            certificado .crt: contenido PEM, ruta a archivo o PEM en base64
    ARCA_KEY             clave privada: contenido PEM, ruta a archivo o PEM en base64
    ARCA_KEY_PASSWORD    (opcional) contraseña de la clave privada, si tiene
    ARCA_PTO_VTA         punto de venta "Web Services" dado de alta en ARCA
    ARCA_CONDICION_IVA   RESPONSABLE_INSCRIPTO | MONOTRIBUTO | EXENTO
    ARCA_PRODUCCION      true = producción; cualquier otro valor = homologación

Datos del emisor para el PDF (opcionales): ARCA_RAZON_SOCIAL, ARCA_NOMBRE_FANTASIA, ARCA_DOMICILIO,
ARCA_IIBB, ARCA_INICIO_ACTIVIDADES.

Las llamadas SOAP se arman a mano (sin dependencias nuevas). Los servidores de
ARCA usan claves DH chicas: se habla con ``DEFAULT@SECLEVEL=1``.
"""

import base64
import json
import os
import ssl
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from xml.etree import ElementTree
from xml.sax.saxutils import escape

import urllib3

# Argentina no tiene horario de verano: UTC-3 fijo (evita depender de tzdata).
ZONA_AR = timezone(timedelta(hours=-3), "ART")

MENSAJE_SIN_CONFIGURAR = "Falta configurar ARCA"

URLS = {
    False: {
        "wsaa": "https://wsaahomo.afip.gov.ar/ws/services/LoginCms",
        "wsfe": "https://wswhomo.afip.gov.ar/wsfev1/service.asmx",
    },
    True: {
        "wsaa": "https://wsaa.afip.gov.ar/ws/services/LoginCms",
        "wsfe": "https://servicios1.afip.gov.ar/wsfev1/service.asmx",
    },
}

NS_WSFE = "http://ar.gov.afip.dif.FEV1/"
URL_QR = "https://www.afip.gob.ar/fe/qr/"

# ------------------------------------------------------------------
# Tablas de ARCA
# ------------------------------------------------------------------

CONDICIONES_EMISOR = ("RESPONSABLE_INSCRIPTO", "MONOTRIBUTO", "EXENTO")

# CondicionIVAReceptorId (FEParamGetCondicionIvaReceptor).
CONDICIONES_RECEPTOR = {
    "RESPONSABLE_INSCRIPTO": 1,
    "EXENTO": 4,
    "CONSUMIDOR_FINAL": 5,
    "MONOTRIBUTO": 6,
    "NO_CATEGORIZADO": 7,
    "MONOTRIBUTO_SOCIAL": 13,
    "NO_ALCANZADO": 15,
    "MONOTRIBUTO_PROMOVIDO": 16,
}

NOMBRES_CONDICION = {
    "RESPONSABLE_INSCRIPTO": "IVA Responsable Inscripto",
    "MONOTRIBUTO": "Responsable Monotributo",
    "EXENTO": "IVA Sujeto Exento",
    "CONSUMIDOR_FINAL": "Consumidor Final",
    "NO_CATEGORIZADO": "Sujeto No Categorizado",
    "MONOTRIBUTO_SOCIAL": "Monotributista Social",
    "NO_ALCANZADO": "IVA No Alcanzado",
    "MONOTRIBUTO_PROMOVIDO": "Monotributo Trabajador Independiente Promovido",
}

# Receptores que reciben factura A de un responsable inscripto.
RECEPTORES_FACTURA_A = {"RESPONSABLE_INSCRIPTO", "MONOTRIBUTO", "MONOTRIBUTO_SOCIAL", "MONOTRIBUTO_PROMOVIDO"}

TIPOS_COMPROBANTE = {"A": 1, "B": 6, "C": 11}
LETRA_POR_TIPO = {v: k for k, v in TIPOS_COMPROBANTE.items()}

DOC_TIPOS = {"CUIT": 80, "CUIL": 86, "DNI": 96, "SIN_IDENTIFICAR": 99}
NOMBRES_DOC = {80: "CUIT", 86: "CUIL", 96: "DNI", 99: "Sin identificar"}

ALICUOTA_IVA_21 = 5  # Id de alícuota 21 % en WSFE
# Alícuotas de IVA (porcentaje) -> Id de WSFE (FEParamGetTiposIva).
ALICUOTAS_IVA = {
    Decimal("0"): 3,
    Decimal("2.5"): 9,
    Decimal("5"): 8,
    Decimal("10.5"): 4,
    Decimal("21"): 5,
    Decimal("27"): 6,
}
ALICUOTA_GENERAL = Decimal("21")
# El envío (flete) se factura siempre al 21 %: criterio conservador, nunca declara
# menos IVA. Ver ARCA_CONFIGURACION.md (Límites).
ALICUOTA_ENVIO = ALICUOTA_GENERAL
CONCEPTO_PRODUCTOS = 1

# Código de error de WSFE cuando el número no es el próximo a autorizar.
ERROR_NUMERO_NO_CORRELATIVO = "10016"
# FECompConsultar: no existe el comprobante pedido.
ERROR_COMPROBANTE_INEXISTENTE = "602"


class ArcaError(Exception):
    """Error de ARCA o de configuración, con un mensaje para mostrar al admin."""

    def __init__(self, mensaje, errores=None, observaciones=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.errores = errores or []
        self.observaciones = observaciones or []


class ArcaDatosInvalidos(ArcaError):
    """Datos del comprobante o del cliente que no sirven (se corrigen en el formulario)."""


class ArcaSinRespuesta(ArcaError):
    """No se supo si ARCA autorizó (corte de red, timeout): hay que verificar."""


# ------------------------------------------------------------------
# Configuración
# ------------------------------------------------------------------

def _texto_pem(valor: str) -> bytes | None:
    """Acepta el PEM tal cual, una ruta a un archivo o el PEM en base64."""
    valor = (valor or "").strip()
    if not valor:
        return None
    if "-----BEGIN" in valor:
        return valor.replace("\\n", "\n").encode()
    if len(valor) < 1024 and os.path.isfile(valor):
        with open(valor, "rb") as archivo:
            return archivo.read()
    try:
        decodificado = base64.b64decode(valor, validate=False)
        if b"-----BEGIN" in decodificado:
            return decodificado
    except Exception:
        pass
    return None


def solo_digitos(valor) -> str:
    return "".join(c for c in str(valor or "") if c.isdigit())


def cuit_valido(cuit) -> bool:
    cuit = solo_digitos(cuit)
    if len(cuit) != 11:
        return False
    pesos = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    resto = sum(int(d) * p for d, p in zip(cuit[:10], pesos)) % 11
    verificador = 0 if resto == 0 else (9 if resto == 1 else 11 - resto)
    return verificador == int(cuit[10])


def _es_verdadero(valor) -> bool:
    return str(valor or "").strip().lower() in ("1", "true", "si", "sí", "yes", "produccion", "producción")


def leer_configuracion(entorno=None) -> dict:
    """Lee y valida la configuración. Nunca devuelve el certificado ni la clave."""
    entorno = os.environ if entorno is None else entorno
    faltan = []
    problemas = []

    cuit = solo_digitos(entorno.get("ARCA_CUIT"))
    if not cuit:
        faltan.append("ARCA_CUIT")
    elif not cuit_valido(cuit):
        problemas.append("ARCA_CUIT no es un CUIT válido")

    pto_vta_texto = str(entorno.get("ARCA_PTO_VTA") or "").strip()
    pto_vta = int(pto_vta_texto) if pto_vta_texto.isdigit() else 0
    if not pto_vta_texto:
        faltan.append("ARCA_PTO_VTA")
    elif not 1 <= pto_vta <= 99998:
        problemas.append("ARCA_PTO_VTA debe ser un número de punto de venta (1 a 99998)")

    condicion = str(entorno.get("ARCA_CONDICION_IVA") or "").strip().upper().replace(" ", "_")
    if condicion in ("RI", "RESPONSABLE"):
        condicion = "RESPONSABLE_INSCRIPTO"
    if condicion in ("MONOTRIBUTISTA",):
        condicion = "MONOTRIBUTO"
    if not condicion:
        faltan.append("ARCA_CONDICION_IVA")
    elif condicion not in CONDICIONES_EMISOR:
        problemas.append("ARCA_CONDICION_IVA debe ser RESPONSABLE_INSCRIPTO, MONOTRIBUTO o EXENTO")

    cert_pem = _texto_pem(entorno.get("ARCA_CERT"))
    key_pem = _texto_pem(entorno.get("ARCA_KEY"))
    if not str(entorno.get("ARCA_CERT") or "").strip():
        faltan.append("ARCA_CERT")
    elif cert_pem is None:
        problemas.append("ARCA_CERT no se pudo leer (PEM, ruta o base64)")
    if not str(entorno.get("ARCA_KEY") or "").strip():
        faltan.append("ARCA_KEY")
    elif key_pem is None:
        problemas.append("ARCA_KEY no se pudo leer (PEM, ruta o base64)")

    certificado = None
    clave = None
    vence_certificado = None
    if cert_pem and key_pem:
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import serialization

            certificado = x509.load_pem_x509_certificate(cert_pem)
            password = entorno.get("ARCA_KEY_PASSWORD") or None
            clave = serialization.load_pem_private_key(
                key_pem, password=password.encode() if password else None
            )
            pub_cert = certificado.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
            pub_clave = clave.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
            if pub_cert != pub_clave:
                problemas.append("La clave privada (ARCA_KEY) no corresponde al certificado (ARCA_CERT)")
            vence = getattr(certificado, "not_valid_after_utc", None) or certificado.not_valid_after.replace(
                tzinfo=timezone.utc
            )
            vence_certificado = vence.isoformat()
            if vence < datetime.now(timezone.utc):
                problemas.append("El certificado de ARCA está vencido: generá uno nuevo")
            sujeto = certificado.subject.rfc4514_string()
            if cuit and cuit not in solo_digitos(sujeto):
                problemas.append("El certificado no es del CUIT configurado en ARCA_CUIT")
        except Exception as error:  # certificado o clave inválidos
            problemas.append(f"Certificado o clave inválidos: {type(error).__name__}")
            certificado = clave = None

    configurado = not faltan and not problemas and certificado is not None and clave is not None
    return {
        "configurado": configurado,
        "faltan": faltan,
        "problemas": problemas,
        "cuit": cuit,
        "pto_vta": pto_vta,
        "condicion_iva": condicion if condicion in CONDICIONES_EMISOR else "",
        "produccion": _es_verdadero(entorno.get("ARCA_PRODUCCION")),
        "vence_certificado": vence_certificado,
        "razon_social": str(entorno.get("ARCA_RAZON_SOCIAL") or "RAPEL").strip(),
        "nombre_fantasia": str(entorno.get("ARCA_NOMBRE_FANTASIA") or "").strip(),
        "domicilio": str(entorno.get("ARCA_DOMICILIO") or "").strip(),
        "iibb": str(entorno.get("ARCA_IIBB") or "").strip(),
        "inicio_actividades": str(entorno.get("ARCA_INICIO_ACTIVIDADES") or "").strip(),
        "_certificado": certificado,
        "_clave": clave,
    }


def estado_publico(config: dict | None = None) -> dict:
    """Lo que ve el panel: sin certificado, clave ni datos sensibles."""
    config = config or leer_configuracion()
    return {
        "configurado": config["configurado"],
        "mensaje": "ARCA configurado" if config["configurado"] else MENSAJE_SIN_CONFIGURAR,
        "faltan": config["faltan"],
        "problemas": config["problemas"],
        "ambiente": "PRODUCCION" if config["produccion"] else "HOMOLOGACION",
        "produccion": config["produccion"],
        "cuit": config["cuit"],
        "punto_venta": config["pto_vta"],
        "condicion_iva": config["condicion_iva"],
        "condicion_iva_texto": NOMBRES_CONDICION.get(config["condicion_iva"], ""),
        "vence_certificado": config["vence_certificado"],
    }


# ------------------------------------------------------------------
# Reglas de comprobante
# ------------------------------------------------------------------

def tipo_comprobante(condicion_emisor: str, condicion_receptor: str) -> str:
    """Letra de la factura: A/B si el emisor es RI, C si es monotributo o exento."""
    if condicion_emisor == "RESPONSABLE_INSCRIPTO":
        return "A" if condicion_receptor in RECEPTORES_FACTURA_A else "B"
    if condicion_emisor in ("MONOTRIBUTO", "EXENTO"):
        return "C"
    raise ArcaDatosInvalidos("Condición frente al IVA del emisor desconocida")


def _dinero(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalizar_alicuota(valor, codigo: str = "") -> Decimal:
    """Alícuota de IVA en porcentaje (21, 10.5, ...). Vacía = 21 %. Otra no soportada = error."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return ALICUOTA_GENERAL
    try:
        alicuota = Decimal(str(valor).replace("%", "").replace(",", ".").strip())
    except Exception:
        alicuota = None
    if alicuota is not None and alicuota.is_finite():
        for conocida in ALICUOTAS_IVA:
            if alicuota == conocida:
                return conocida
    referencia = f" del producto {codigo}" if codigo else ""
    raise ArcaDatosInvalidos(
        f"La alícuota de IVA{referencia} ({valor}) no es válida: usá 0, 2,5, 5, 10,5, 21 o 27"
    )


def _texto_alicuota(alicuota) -> str:
    """21 -> '21', 10.5 -> '10,5' (para leyendas)."""
    alicuota = Decimal(str(alicuota))
    return (f"{alicuota.normalize():f}").replace(".", ",")


def _repartir_centavos(total: int, pesos: list) -> list:
    """Reparte ``total`` centavos en proporción a ``pesos`` (mayor resto). La suma es exacta."""
    pesos = [max(Decimal(str(p)), Decimal(0)) for p in pesos]
    suma = sum(pesos)
    if not pesos:
        return []
    if suma <= 0:
        pesos = [Decimal(1)] * len(pesos)
        suma = Decimal(len(pesos))
    exactos = [Decimal(total) * p / suma for p in pesos]
    partes = [int(e.to_integral_value(rounding="ROUND_FLOOR")) for e in exactos]
    resto = total - sum(partes)
    orden = sorted(range(len(pesos)), key=lambda i: (exactos[i] - partes[i], pesos[i]), reverse=True)
    paso = 1 if resto >= 0 else -1
    for i in range(abs(resto)):
        partes[orden[i % len(orden)]] += paso
    return partes


def _neto_de(total_c: int, alicuota: Decimal) -> tuple[int, int]:
    """(neto, iva) en centavos de un importe con IVA incluido; neto + iva == total.

    Busca, cerca de total / (1 + alícuota), el neto cuyo IVA redondeado
    (neto x alícuota) cierra exacto con el total. Si no existe (saltos de
    redondeo), usa iva = total - neto: difiere a lo sumo 1 centavo de
    neto x alícuota, dentro de la tolerancia de WSFE.
    """
    tasa = alicuota / Decimal(100)
    base = int((Decimal(total_c) / (1 + tasa)).to_integral_value(rounding=ROUND_HALF_UP))
    for neto in (base, base - 1, base + 1):
        iva = int((Decimal(neto) * tasa).to_integral_value(rounding=ROUND_HALF_UP))
        if neto >= 0 and neto + iva == total_c:
            return neto, iva
    return base, total_c - base


def _centavos(valor) -> int:
    return int((_dinero(valor) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def _pesos_c(centavos: int) -> Decimal:
    return (Decimal(centavos) / 100).quantize(Decimal("0.01"))


def calcular_importes(total, letra: str, renglones=None, envio=0) -> dict:
    """Importes del comprobante a partir del total final (precios con IVA incluido).

    ``renglones``: lista de {"importe": con IVA y descuentos propios del renglón,
    "alicuota": 21, 10.5, ...} en el orden del pedido. ``envio``: costo de envío
    con IVA (va al 21 %). Lo que falte o sobre entre esos importes y el total
    (cupón, ajuste manual) se prorratea entre los renglones de productos.

    A y B discriminan IVA por alícuota; C no discrimina IVA. Siempre se cumple
    neto + iva == total y, por alícuota, base + iva == total de esa alícuota.
    """
    total = _dinero(total)
    if total <= 0:
        raise ArcaDatosInvalidos("El pedido no tiene importe para facturar")
    if letra not in ("A", "B"):
        return {"total": total, "neto": total, "iva": Decimal("0.00"), "alicuota": 0,
                "alicuotas": [], "renglones": [], "envio": None}

    total_c = _centavos(total)
    envio_c = max(_centavos(envio), 0)
    lineas = []  # (indice | "envio", alicuota, peso en centavos)
    for indice, renglon in enumerate(renglones or []):
        alicuota = normalizar_alicuota(renglon.get("alicuota"), renglon.get("codigo", ""))
        lineas.append((indice, alicuota, max(_centavos(renglon.get("importe")), 0)))
    productos = lineas
    if not productos or sum(p for _, _, p in productos) <= 0:
        # Pedido sin renglones útiles (muy viejo o cargado a mano): todo al 21 %.
        finales = [("total", ALICUOTA_GENERAL, total_c)]
    elif envio_c <= total_c:
        partes = _repartir_centavos(total_c - envio_c, [p for _, _, p in productos])
        finales = [(i, a, c) for (i, a, _), c in zip(productos, partes)]
        if envio_c:
            finales.append(("envio", ALICUOTA_ENVIO, envio_c))
    else:
        # El total quedó por debajo del envío (ajuste manual): se prorratea todo.
        todos = productos + [("envio", ALICUOTA_ENVIO, envio_c)]
        partes = _repartir_centavos(total_c, [p for _, _, p in todos])
        finales = [(i, a, c) for (i, a, _), c in zip(todos, partes)]

    grupos = {}
    for indice, alicuota, centavos in finales:
        grupos.setdefault(alicuota, []).append((indice, centavos))

    alicuotas = []
    detalle = {}
    for alicuota in sorted(grupos, reverse=True):
        miembros = grupos[alicuota]
        total_g = sum(c for _, c in miembros)
        neto_g, iva_g = _neto_de(total_g, alicuota)
        # Neto por renglón: proporcional y con suma exacta al neto de la alícuota.
        netos = _repartir_centavos(neto_g, [c for _, c in miembros])
        for (indice, centavos), neto_r in zip(miembros, netos):
            detalle[indice] = {"alicuota": float(alicuota), "total": _pesos_c(centavos), "neto": _pesos_c(neto_r)}
        alicuotas.append({
            "alicuota": float(alicuota),
            "id": ALICUOTAS_IVA[alicuota],
            "base": _pesos_c(neto_g),
            "iva": _pesos_c(iva_g),
            "total": _pesos_c(total_g),
        })

    neto = sum((a["base"] for a in alicuotas), Decimal("0.00"))
    iva = sum((a["iva"] for a in alicuotas), Decimal("0.00"))
    lineas_salida = [
        {"indice": i, **detalle[i]} for i in sorted(k for k in detalle if isinstance(k, int))
    ]
    unica = alicuotas[0]["alicuota"] if len(alicuotas) == 1 else None
    if unica is not None and float(unica).is_integer():
        unica = int(unica)
    return {
        "total": total,
        "neto": neto,
        "iva": iva,
        "alicuota": unica,
        "alicuotas": alicuotas,
        "renglones": lineas_salida,
        "envio": detalle.get("envio"),
    }


def importes_serializables(importes: dict) -> dict:
    """Los importes con Decimal pasados a float (para Mongo y JSON)."""
    def convertir(valor):
        if isinstance(valor, Decimal):
            return float(valor)
        if isinstance(valor, dict):
            return {k: convertir(v) for k, v in valor.items()}
        if isinstance(valor, list):
            return [convertir(v) for v in valor]
        return valor
    return convertir(importes)


def validar_receptor(letra: str, doc_tipo: int, doc_nro: str, condicion_receptor: str):
    doc_nro = solo_digitos(doc_nro)
    if condicion_receptor not in CONDICIONES_RECEPTOR:
        raise ArcaDatosInvalidos("Condición frente al IVA del cliente inválida")
    if doc_tipo not in NOMBRES_DOC:
        raise ArcaDatosInvalidos("Tipo de documento inválido (CUIT, CUIL, DNI o sin identificar)")
    if letra == "A" and doc_tipo != 80:
        raise ArcaDatosInvalidos("La factura A requiere el CUIT del cliente")
    if doc_tipo in (80, 86) and not cuit_valido(doc_nro):
        raise ArcaDatosInvalidos("El CUIT/CUIL del cliente no es válido")
    if doc_tipo == 96 and not 6 <= len(doc_nro) <= 9:
        raise ArcaDatosInvalidos("El DNI del cliente no es válido")
    if doc_tipo == 99 and condicion_receptor != "CONSUMIDOR_FINAL":
        raise ArcaDatosInvalidos("Solo un consumidor final puede quedar sin identificar")
    if condicion_receptor != "CONSUMIDOR_FINAL" and doc_tipo not in (80, 86):
        raise ArcaDatosInvalidos("Para esa condición frente al IVA hace falta el CUIT del cliente")
    return doc_nro if doc_tipo != 99 else "0"


# ------------------------------------------------------------------
# Transporte SOAP
# ------------------------------------------------------------------

_pool = None


def _pool_https():
    global _pool
    if _pool is None:
        contexto = ssl.create_default_context()
        contexto.set_ciphers("DEFAULT@SECLEVEL=1")
        _pool = urllib3.PoolManager(ssl_context=contexto, retries=False)
    return _pool


def enviar_soap(url: str, accion: str, sobre: str, timeout: float = 30) -> str:
    """POST SOAP. Errores de red -> ArcaSinRespuesta (no se sabe si llegó)."""
    try:
        respuesta = _pool_https().request(
            "POST",
            url,
            body=sobre.encode("utf-8"),
            headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{accion}"' if accion else '""'},
            timeout=urllib3.Timeout(connect=10, read=timeout),
        )
    except Exception as error:
        raise ArcaSinRespuesta(f"Sin respuesta de ARCA ({type(error).__name__})")
    texto = respuesta.data.decode("utf-8", errors="replace")
    if respuesta.status >= 500 and "Fault" not in texto:
        raise ArcaSinRespuesta(f"ARCA respondió HTTP {respuesta.status}")
    return texto


def _local(etiqueta: str) -> str:
    return etiqueta.rsplit("}", 1)[-1]


def _buscar(nodo, nombre):
    for hijo in nodo.iter():
        if _local(hijo.tag) == nombre:
            return hijo
    return None


def _texto(nodo, nombre, defecto=""):
    hallado = _buscar(nodo, nombre) if nodo is not None else None
    return (hallado.text or "").strip() if hallado is not None and hallado.text else defecto


def _parsear(texto: str):
    try:
        raiz = ElementTree.fromstring(texto)
    except ElementTree.ParseError:
        raise ArcaError("Respuesta de ARCA ilegible")
    falla = _buscar(raiz, "Fault")
    if falla is not None:
        mensaje = _texto(falla, "faultstring") or "Error SOAP"
        raise ArcaError(f"ARCA: {mensaje}")
    return raiz


def _motivos(mensajes) -> str:
    return "; ".join(f"{m['codigo']} {m['mensaje']}".strip() for m in mensajes)


def _lista_mensajes(nodo, contenedor, item):
    salida = []
    caja = _buscar(nodo, contenedor) if nodo is not None else None
    if caja is None:
        return salida
    for hijo in caja:
        if _local(hijo.tag) == item:
            salida.append({"codigo": _texto(hijo, "Code"), "mensaje": _texto(hijo, "Msg")})
    return salida


# ------------------------------------------------------------------
# WSAA: ticket de acceso
# ------------------------------------------------------------------

def armar_tra(servicio: str = "wsfe", ahora: datetime | None = None) -> str:
    ahora = (ahora or datetime.now(ZONA_AR)).astimezone(ZONA_AR).replace(microsecond=0)
    desde = (ahora - timedelta(minutes=10)).isoformat()
    hasta = (ahora + timedelta(minutes=10)).isoformat()
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<loginTicketRequest version="1.0"><header>'
        f"<uniqueId>{int(ahora.timestamp())}</uniqueId>"
        f"<generationTime>{desde}</generationTime>"
        f"<expirationTime>{hasta}</expirationTime>"
        f"</header><service>{escape(servicio)}</service></loginTicketRequest>"
    )


def firmar_tra(tra: str, certificado, clave) -> str:
    """CMS (PKCS#7) con el TRA adentro, en DER y base64, como pide loginCms."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.serialization import pkcs7

    firmado = (
        pkcs7.PKCS7SignatureBuilder()
        .set_data(tra.encode("utf-8"))
        .add_signer(certificado, clave, hashes.SHA256())
        .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.Binary])
    )
    return base64.b64encode(firmado).decode("ascii")


def _login_cms(cms: str, produccion: bool) -> dict:
    sobre = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:wsaa="http://wsaa.view.sua.dvadac.desein.afip.gov">'
        f"<soapenv:Body><wsaa:loginCms><wsaa:in0>{cms}</wsaa:in0></wsaa:loginCms></soapenv:Body>"
        "</soapenv:Envelope>"
    )
    try:
        texto = enviar_soap(URLS[produccion]["wsaa"], "", sobre)
    except ArcaSinRespuesta as error:
        raise ArcaError(f"No se pudo iniciar sesión en ARCA: {error.mensaje}")
    try:
        raiz = _parsear(texto)
    except ArcaError as error:
        if "TA valido" in error.mensaje:
            raise ArcaError(
                "ARCA ya entregó un ticket de acceso vigente que no quedó guardado; "
                "se puede volver a emitir cuando venza (hasta 12 horas)."
            )
        if "Computador no autorizado" in error.mensaje or "no autorizado" in error.mensaje.lower():
            raise ArcaError(
                f"{error.mensaje}. Revisá en ARCA que el certificado tenga asociado el servicio "
                "\"Facturación electrónica\" (wsfe)."
            )
        raise
    retorno = _texto(raiz, "loginCmsReturn")
    if not retorno:
        raise ArcaError("ARCA no devolvió el ticket de acceso")
    ticket = ElementTree.fromstring(retorno.encode("utf-8"))
    token = _texto(ticket, "token")
    sign = _texto(ticket, "sign")
    vence = _texto(ticket, "expirationTime")
    if not token or not sign:
        raise ArcaError("Ticket de acceso de ARCA incompleto")
    return {"token": token, "sign": sign, "vence": vence}


_tickets_memoria = {}


def obtener_ticket(config: dict, database=None, servicio: str = "wsfe") -> dict:
    """Ticket de acceso (token/sign) reutilizado hasta 10 minutos antes de vencer.

    Se guarda en memoria y en la colección ``arca_tickets`` porque WSAA rechaza
    pedir otro mientras el anterior siga vigente (y Cloud Run reinicia instancias).
    """
    clave = f"{config['cuit']}:{servicio}:{'prod' if config['produccion'] else 'homo'}"
    ahora = datetime.now(timezone.utc)

    def vigente(ticket):
        try:
            vence = datetime.fromisoformat(ticket["vence"])
            return vence - timedelta(minutes=10) > ahora
        except Exception:
            return False

    ticket = _tickets_memoria.get(clave)
    if ticket and vigente(ticket):
        return ticket
    if database is not None:
        try:
            guardado = database.arca_tickets.find_one({"_id": clave})
            if guardado and vigente(guardado):
                ticket = {"token": guardado["token"], "sign": guardado["sign"], "vence": guardado["vence"]}
                _tickets_memoria[clave] = ticket
                return ticket
        except Exception:
            pass

    cms = firmar_tra(armar_tra(servicio), config["_certificado"], config["_clave"])
    ticket = _login_cms(cms, config["produccion"])
    _tickets_memoria[clave] = ticket
    if database is not None:
        try:
            database.arca_tickets.update_one({"_id": clave}, {"$set": dict(ticket)}, upsert=True)
        except Exception:
            pass
    return ticket


# ------------------------------------------------------------------
# WSFEv1
# ------------------------------------------------------------------

def _auth_xml(ticket: dict, cuit: str) -> str:
    return (
        f"<ar:Auth><ar:Token>{escape(ticket['token'])}</ar:Token>"
        f"<ar:Sign>{escape(ticket['sign'])}</ar:Sign><ar:Cuit>{cuit}</ar:Cuit></ar:Auth>"
    )


def _sobre_wsfe(metodo: str, cuerpo: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
        f'xmlns:ar="{NS_WSFE}"><soap:Body><ar:{metodo}>{cuerpo}</ar:{metodo}></soap:Body></soap:Envelope>'
    )


def _llamar_wsfe(config: dict, ticket: dict, metodo: str, cuerpo: str):
    sobre = _sobre_wsfe(metodo, _auth_xml(ticket, config["cuit"]) + cuerpo)
    texto = enviar_soap(URLS[config["produccion"]]["wsfe"], NS_WSFE + metodo, sobre)
    return _parsear(texto)


def ultimo_autorizado(config: dict, ticket: dict, cbte_tipo: int) -> int:
    """FECompUltimoAutorizado: último número autorizado para el punto de venta y tipo."""
    cuerpo = f"<ar:PtoVta>{config['pto_vta']}</ar:PtoVta><ar:CbteTipo>{cbte_tipo}</ar:CbteTipo>"
    try:
        raiz = _llamar_wsfe(config, ticket, "FECompUltimoAutorizado", cuerpo)
    except ArcaSinRespuesta as error:
        raise ArcaError(f"No se pudo consultar el último comprobante: {error.mensaje}")
    errores = _lista_mensajes(raiz, "Errors", "Err")
    if errores:
        raise ArcaError(f"ARCA rechazó la consulta del último comprobante: {_motivos(errores)}", errores=errores)
    numero = _texto(raiz, "CbteNro", "0")
    return int(numero) if numero.isdigit() else 0


def consultar_comprobante(config: dict, ticket: dict, cbte_tipo: int, numero: int) -> dict | None:
    """FECompConsultar: datos de un comprobante ya autorizado, o None si no existe."""
    cuerpo = (
        "<ar:FeCompConsReq>"
        f"<ar:CbteTipo>{cbte_tipo}</ar:CbteTipo><ar:CbteNro>{numero}</ar:CbteNro>"
        f"<ar:PtoVta>{config['pto_vta']}</ar:PtoVta></ar:FeCompConsReq>"
    )
    try:
        raiz = _llamar_wsfe(config, ticket, "FECompConsultar", cuerpo)
    except ArcaSinRespuesta as error:
        raise ArcaError(f"No se pudo consultar el comprobante en ARCA: {error.mensaje}")
    errores = _lista_mensajes(raiz, "Errors", "Err")
    if errores and any(e["codigo"] != ERROR_COMPROBANTE_INEXISTENTE for e in errores):
        raise ArcaError(f"ARCA rechazó la consulta del comprobante: {_motivos(errores)}", errores=errores)
    resultado = _buscar(raiz, "ResultGet")
    if resultado is None or not _texto(resultado, "CodAutorizacion"):
        return None
    return {
        "cae": _texto(resultado, "CodAutorizacion"),
        "cae_vencimiento": _texto(resultado, "FchVto"),
        "numero": int(_texto(resultado, "CbteDesde", str(numero)) or numero),
        "fecha": _texto(resultado, "CbteFch"),
        "total": _texto(resultado, "ImpTotal"),
        "doc_nro": _texto(resultado, "DocNro"),
        "resultado": _texto(resultado, "Resultado"),
    }


def armar_detalle(numero: int, fecha: str, doc_tipo: int, doc_nro: str, importes: dict,
                  letra: str, condicion_receptor: str) -> str:
    """FECAEDetRequest en el orden exacto del WSDL."""
    def f(valor):
        return f"{_dinero(valor):.2f}"

    iva = ""
    if letra in ("A", "B"):
        alicuotas = importes.get("alicuotas") or [
            {"id": ALICUOTA_IVA_21, "base": importes["neto"], "iva": importes["iva"]}
        ]
        iva = "<ar:Iva>" + "".join(
            "<ar:AlicIva>"
            f"<ar:Id>{a['id']}</ar:Id><ar:BaseImp>{f(a['base'])}</ar:BaseImp>"
            f"<ar:Importe>{f(a['iva'])}</ar:Importe>"
            "</ar:AlicIva>"
            for a in alicuotas
        ) + "</ar:Iva>"
    return (
        "<ar:FECAEDetRequest>"
        f"<ar:Concepto>{CONCEPTO_PRODUCTOS}</ar:Concepto>"
        f"<ar:DocTipo>{doc_tipo}</ar:DocTipo><ar:DocNro>{solo_digitos(doc_nro) or 0}</ar:DocNro>"
        f"<ar:CbteDesde>{numero}</ar:CbteDesde><ar:CbteHasta>{numero}</ar:CbteHasta>"
        f"<ar:CbteFch>{fecha}</ar:CbteFch>"
        f"<ar:ImpTotal>{f(importes['total'])}</ar:ImpTotal><ar:ImpTotConc>0.00</ar:ImpTotConc>"
        f"<ar:ImpNeto>{f(importes['neto'])}</ar:ImpNeto><ar:ImpOpEx>0.00</ar:ImpOpEx>"
        f"<ar:ImpTrib>0.00</ar:ImpTrib><ar:ImpIVA>{f(importes['iva'])}</ar:ImpIVA>"
        "<ar:MonId>PES</ar:MonId><ar:MonCotiz>1</ar:MonCotiz>"
        f"<ar:CondicionIVAReceptorId>{CONDICIONES_RECEPTOR[condicion_receptor]}</ar:CondicionIVAReceptorId>"
        f"{iva}"
        "</ar:FECAEDetRequest>"
    )


def solicitar_cae(config: dict, ticket: dict, cbte_tipo: int, detalle: str) -> dict:
    """FECAESolicitar de un comprobante. Devuelve CAE o lanza ArcaError con los motivos."""
    cuerpo = (
        "<ar:FeCAEReq><ar:FeCabReq><ar:CantReg>1</ar:CantReg>"
        f"<ar:PtoVta>{config['pto_vta']}</ar:PtoVta><ar:CbteTipo>{cbte_tipo}</ar:CbteTipo>"
        f"</ar:FeCabReq><ar:FeDetReq>{detalle}</ar:FeDetReq></ar:FeCAEReq>"
    )
    raiz = _llamar_wsfe(config, ticket, "FECAESolicitar", cuerpo)  # ArcaSinRespuesta sube tal cual
    errores = _lista_mensajes(raiz, "Errors", "Err")
    det = _buscar(raiz, "FECAEDetResponse")
    observaciones = _lista_mensajes(det, "Observaciones", "Obs") if det is not None else []
    resultado = _texto(det, "Resultado") if det is not None else ""
    cae = _texto(det, "CAE") if det is not None else ""
    if resultado != "A" or not cae:
        motivos = _motivos(errores + observaciones)
        raise ArcaError(
            f"ARCA rechazó la factura{': ' + motivos if motivos else ''}",
            errores=errores,
            observaciones=observaciones,
        )
    return {
        "cae": cae,
        "cae_vencimiento": _texto(det, "CAEFchVto"),
        "numero": int(_texto(det, "CbteDesde", "0") or 0),
        "fecha": _texto(det, "CbteFch"),
        "observaciones": observaciones,
    }


# ------------------------------------------------------------------
# QR de ARCA
# ------------------------------------------------------------------

def url_qr(*, fecha: str, cuit: str, pto_vta: int, cbte_tipo: int, numero: int, total,
           doc_tipo: int, doc_nro: str, cae: str) -> str:
    """URL del QR según la especificación de ARCA (RG 4892), versión 1."""
    if len(fecha) == 8 and fecha.isdigit():
        fecha = f"{fecha[:4]}-{fecha[4:6]}-{fecha[6:]}"
    datos = {
        "ver": 1,
        "fecha": fecha,
        "cuit": int(solo_digitos(cuit)),
        "ptoVta": int(pto_vta),
        "tipoCmp": int(cbte_tipo),
        "nroCmp": int(numero),
        "importe": float(_dinero(total)),
        "moneda": "PES",
        "ctz": 1,
        "tipoDocRec": int(doc_tipo),
        "nroDocRec": int(solo_digitos(doc_nro) or 0),
        "tipoCodAut": "E",
        "codAut": int(solo_digitos(cae)),
    }
    carga = base64.b64encode(json.dumps(datos, separators=(",", ":")).encode()).decode()
    return f"{URL_QR}?p={carga}"


def fecha_hoy() -> str:
    return datetime.now(ZONA_AR).strftime("%Y%m%d")


def fecha_legible(aaaammdd: str) -> str:
    texto = solo_digitos(aaaammdd)
    if len(texto) != 8:
        return aaaammdd or ""
    return f"{texto[6:]}/{texto[4:6]}/{texto[:4]}"


def numero_formateado(pto_vta: int, numero: int) -> str:
    return f"{int(pto_vta):05d}-{int(numero):08d}"
