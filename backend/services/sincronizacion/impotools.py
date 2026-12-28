"""Conector Impotools (esqueleto listo para activar).

Se activa SOLO si existen las variables de entorno IMPOTOOLS_USER e
IMPOTOOLS_PASSWORD. Las credenciales nunca se guardan en el código ni en la
base, ni se escriben en logs.

Qué hace por cada oferta vinculada a un proveedor con conector "impotools":
- abre la ficha del producto (el link de la oferta, ej.
  https://www.impotools.com.ar/ecommerce/1234) o, si no hay link y está
  configurada IMPOTOOLS_URL_BUSQUEDA, busca por el SKU del proveedor;
- lee precio sin IVA, stock ("Disponible: N") y el código del artículo;
- espera IMPOTOOLS_DELAY_SEGUNDOS entre pedidos (mínimo 1 s) y no descarga
  imágenes (Impotools bloquea bots en imágenes);
- si aparece el desafío anti-bot o un 429, frena la corrida.

PENDIENTE al tener credenciales: confirmar la URL y los nombres de campos del
formulario de login (IMPOTOOLS_LOGIN_URL, IMPOTOOLS_CAMPO_USUARIO,
IMPOTOOLS_CAMPO_PASSWORD) y si la ficha muestra el costo del comercio.
"""

import html
import json
import os
import re
import time
from urllib.parse import quote, urljoin, urlparse

from services.sincronizacion.base import (
    BloqueoAntibot,
    Conector,
    ErrorConector,
    LimiteDeTasa,
    ResultadoConsulta,
)

AGENTE = "RAPEL-sincronizador/1.0 (+contacto: administrador de la tienda)"
MARCAS_DESAFIO = ("One moment", "cf-challenge", "Just a moment")


def _numero_ar(texto: str) -> float | None:
    try:
        return float(texto.replace(".", "").replace(",", "."))
    except (AttributeError, ValueError):
        return None


def parsear_ficha(contenido: str) -> ResultadoConsulta:
    """Extrae precio, stock y código de la ficha /ecommerce/<id> de Impotools."""
    if any(marca in contenido for marca in MARCAS_DESAFIO):
        raise BloqueoAntibot("Impotools mostró el desafío anti-bot.")

    precio = None
    coincidencia = re.search(r'cmse-articuloModal-precio">\s*<span>\s*\$\s*([\d\.,]+)', contenido)
    if coincidencia:
        precio = _numero_ar(coincidencia.group(1))
    if precio is None:
        for bloque in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', contenido, re.S):
            try:
                datos = json.loads(bloque)
            except ValueError:
                continue
            ofertas = datos.get("offers") if isinstance(datos, dict) else None
            if isinstance(ofertas, dict) and ofertas.get("price") is not None:
                try:
                    # El JSON-LD trae precio CON IVA: se informa aparte.
                    return _resultado(contenido, None, extra={"precio_con_iva": float(ofertas["price"])})
                except (TypeError, ValueError):
                    pass
    return _resultado(contenido, precio)


def _resultado(contenido: str, precio, extra=None) -> ResultadoConsulta:
    stock = None
    coincidencia = re.search(r"Disponible:\s*(\d+)", contenido)
    if coincidencia:
        stock = int(coincidencia.group(1))
    codigo = ""
    encabezado = re.search(r"<h4>(.*?)</h4>\s*<span>(.*?)</span>", contenido, re.S)
    if encabezado:
        marca_codigo = html.unescape(re.sub(r"<[^>]+>", "", encabezado.group(2))).strip()
        partes = re.match(r"^(.*?)\s*-\s*(.*)$", marca_codigo)
        codigo = (partes.group(2) if partes else marca_codigo).strip()
    encontrado = precio is not None or stock is not None or bool(extra)
    if stock is None:
        disponibilidad = "DESCONOCIDO"
    else:
        disponibilidad = "DISPONIBLE" if stock > 0 else "SIN_STOCK"
    return ResultadoConsulta(
        encontrado=encontrado, precio=precio, stock=stock,
        disponibilidad=disponibilidad, codigo=codigo, extra=extra or {},
    )


class ConectorImpotools(Conector):
    nombre = "impotools"
    descripcion = "Impotools (impotools.com.ar): stock y precio por ficha de producto."

    def __init__(self, sesion=None, dormir=time.sleep, entorno=None):
        self._entorno = entorno if entorno is not None else os.environ
        self._sesion = sesion
        self._dormir = dormir
        self._ultimo_pedido = 0.0

    # ---------- configuración ----------
    def _env(self, clave, defecto=""):
        return str(self._entorno.get(clave, defecto) or defecto).strip()

    @property
    def base_url(self):
        return self._env("IMPOTOOLS_BASE_URL", "https://www.impotools.com.ar").rstrip("/")

    @property
    def demora(self) -> float:
        try:
            return max(1.0, float(self._env("IMPOTOOLS_DELAY_SEGUNDOS", "3")))
        except ValueError:
            return 3.0

    @property
    def maximo_por_corrida(self) -> int:
        try:
            return max(1, min(500, int(self._env("IMPOTOOLS_MAX_POR_CORRIDA", "50"))))
        except ValueError:
            return 50

    def habilitado(self) -> bool:
        return bool(self._env("IMPOTOOLS_USER") and self._env("IMPOTOOLS_PASSWORD"))

    def motivo_deshabilitado(self) -> str:
        if self.habilitado():
            return ""
        return "Faltan las variables IMPOTOOLS_USER e IMPOTOOLS_PASSWORD en el servidor."

    # ---------- HTTP con demora ----------
    def _http(self):
        if self._sesion is None:
            import requests
            self._sesion = requests.Session()
            self._sesion.headers.update({"User-Agent": AGENTE, "Accept": "text/html"})
        return self._sesion

    def _esperar(self):
        transcurrido = time.monotonic() - self._ultimo_pedido
        if self._ultimo_pedido and transcurrido < self.demora:
            self._dormir(self.demora - transcurrido)
        self._ultimo_pedido = time.monotonic()

    def _pedir(self, metodo, url, **kwargs):
        self._esperar()
        try:
            respuesta = self._http().request(metodo, url, timeout=25, allow_redirects=True, **kwargs)
        except Exception as error:
            raise ErrorConector(f"No se pudo conectar con Impotools ({type(error).__name__}).") from error
        if respuesta.status_code == 429:
            raise LimiteDeTasa("Impotools pidió esperar (429).")
        if respuesta.status_code >= 500:
            raise ErrorConector(f"Impotools respondió {respuesta.status_code}.")
        texto = respuesta.text or ""
        if any(marca in texto for marca in MARCAS_DESAFIO):
            raise BloqueoAntibot("Impotools mostró el desafío anti-bot.")
        return respuesta

    # ---------- contrato ----------
    def iniciar_sesion(self) -> None:
        if not self.habilitado():
            raise ErrorConector(self.motivo_deshabilitado())
        url = self._env("IMPOTOOLS_LOGIN_URL", f"{self.base_url}/ecommerce/login")
        campos = {
            self._env("IMPOTOOLS_CAMPO_USUARIO", "email"): self._env("IMPOTOOLS_USER"),
            self._env("IMPOTOOLS_CAMPO_PASSWORD", "password"): self._env("IMPOTOOLS_PASSWORD"),
        }
        respuesta = self._pedir("POST", url, data=campos)
        if respuesta.status_code in (401, 403):
            raise ErrorConector("Impotools rechazó el usuario o la contraseña.")
        if respuesta.status_code >= 400:
            raise ErrorConector(f"El login de Impotools respondió {respuesta.status_code}.")

    def _url_de_oferta(self, oferta: dict) -> str:
        link = str(oferta.get("link") or "").strip()
        if link:
            dominio = urlparse(link).netloc.lower()
            if dominio.endswith(urlparse(self.base_url).netloc.lower().replace("www.", "")):
                return link
        return ""

    def _buscar_por_sku(self, sku: str) -> str:
        plantilla = self._env("IMPOTOOLS_URL_BUSQUEDA")
        if not plantilla or not sku:
            return ""
        respuesta = self._pedir("GET", plantilla.replace("{sku}", quote(sku)))
        enlaces = re.findall(r'href="(/ecommerce/\d+)"', respuesta.text or "")
        return urljoin(self.base_url, enlaces[0]) if enlaces else ""

    def consultar(self, oferta: dict) -> ResultadoConsulta:
        sku = str(oferta.get("sku_proveedor") or "").strip()
        url = self._url_de_oferta(oferta) or self._buscar_por_sku(sku)
        if not url:
            return ResultadoConsulta(encontrado=False, error="Sin link de Impotools ni búsqueda por SKU configurada.")
        respuesta = self._pedir("GET", url)
        if respuesta.status_code == 404:
            return ResultadoConsulta(encontrado=False, link=url, error="La ficha ya no existe en Impotools.")
        resultado = parsear_ficha(respuesta.text or "")
        resultado.link = url
        if sku and resultado.codigo and resultado.codigo.upper() != sku.upper():
            resultado.error = f"El código de la ficha ({resultado.codigo}) no coincide con el SKU ({sku})."
            resultado.encontrado = False
        return resultado

    def cerrar(self) -> None:
        if self._sesion is not None:
            try:
                self._sesion.close()
            except Exception:
                pass
