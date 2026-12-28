"""Etapa 4: antifraude que no traba la compra y control interno.

- Configuración antifraude en ``configuracion`` (``_id: "antifraude"``). Sin
  documento, el puntaje de riesgo y la verificación de email están APAGADOS.
- Límites de intentos (login y checkout) en memoria por instancia.
- Puntaje de riesgo por pedido: solo marca "revisar"; nunca bloquea.
- Sello de integridad de los importes del pedido (HMAC) para detectar
  cambios hechos por fuera del sistema.
"""

import hashlib
import hmac
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone

ID_ANTIFRAUDE = "antifraude"

ANTIFRAUDE_PREDETERMINADO = {
    "activo": False,
    # Monto a partir del cual un pedido se considera alto (ARS).
    "monto_alto": 300000.0,
    # Puntaje desde el cual el pedido queda "para revisar".
    "umbral_revision": 50,
    # Verificación de email antes del primer pago online con tarjeta mayor a este
    # monto. None/0 = apagada.
    "verificacion_email_monto": 0.0,
    "dias_cuenta_nueva": 7,
    "max_pagos_fallidos": 3,
    "max_pedidos_ventana": 3,
    "ventana_minutos": 60,
}

CAMPOS_NUMERICOS = {
    "monto_alto": (0, 1e10), "umbral_revision": (1, 100), "verificacion_email_monto": (0, 1e10),
    "dias_cuenta_nueva": (1, 365), "max_pagos_fallidos": (1, 100), "max_pedidos_ventana": (1, 100),
    "ventana_minutos": (1, 10080),
}


def _dict(valor) -> dict:
    return valor if isinstance(valor, dict) else {}


def configuracion_antifraude(database) -> dict:
    try:
        guardado = _dict(database.configuracion.find_one({"_id": ID_ANTIFRAUDE}))
    except Exception:
        guardado = {}
    resultado = dict(ANTIFRAUDE_PREDETERMINADO)
    if isinstance(guardado.get("activo"), bool):
        resultado["activo"] = guardado["activo"]
    for campo, (minimo, maximo) in CAMPOS_NUMERICOS.items():
        valor = guardado.get(campo)
        if isinstance(valor, (int, float)) and not isinstance(valor, bool) and minimo <= valor <= maximo:
            resultado[campo] = valor
    return resultado


def guardar_configuracion_antifraude(database, cambios: dict, usuario_email: str):
    actual = configuracion_antifraude(database)
    nuevo = dict(actual)
    if isinstance(cambios.get("activo"), bool):
        nuevo["activo"] = cambios["activo"]
    for campo, (minimo, maximo) in CAMPOS_NUMERICOS.items():
        valor = cambios.get(campo)
        if valor is None:
            continue
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not minimo <= valor <= maximo:
            raise ValueError(f"Valor inválido para {campo}.")
        nuevo[campo] = valor
    documento = dict(nuevo, actualizado=datetime.now(timezone.utc), actualizado_por=usuario_email)
    database.configuracion.update_one({"_id": ID_ANTIFRAUDE}, {"$set": documento}, upsert=True)
    return actual, nuevo


# ==========================================
# LÍMITES DE INTENTOS (en memoria, por instancia)
# ==========================================

class LimitadorIntentos:
    def __init__(self, maximo: int, ventana_segundos: int):
        self.maximo = maximo
        self.ventana = ventana_segundos
        self._registros: dict[str, list[float]] = {}
        self._candado = threading.Lock()

    def _recientes(self, clave: str, ahora: float) -> list[float]:
        return [t for t in self._registros.get(clave, []) if ahora - t < self.ventana]

    def superado(self, clave: str) -> bool:
        """True si la clave ya alcanzó el máximo (sin sumar un intento)."""
        ahora = time.monotonic()
        with self._candado:
            recientes = self._recientes(clave, ahora)
            self._registros[clave] = recientes
            return len(recientes) >= self.maximo

    def sumar(self, clave: str) -> bool:
        """Suma un intento. Devuelve True si quedó por encima del máximo."""
        ahora = time.monotonic()
        with self._candado:
            recientes = self._recientes(clave, ahora)
            superado = len(recientes) >= self.maximo
            if not superado:
                recientes.append(ahora)
            self._registros[clave] = recientes
            if len(self._registros) > 10000:
                self._registros.clear()
            return superado

    def limpiar(self, clave: str | None = None):
        with self._candado:
            if clave is None:
                self._registros.clear()
            else:
                self._registros.pop(clave, None)


def _entero_env(nombre: str, predeterminado: int) -> int:
    try:
        return max(1, int(os.getenv(nombre, "") or predeterminado))
    except ValueError:
        return predeterminado


# Login: intentos fallidos por email y pedidos por IP (generosos: no traban a nadie normal).
LOGIN_FALLIDOS_EMAIL = LimitadorIntentos(_entero_env("LIMITE_LOGIN_FALLIDOS", 8), 15 * 60)
LOGIN_POR_IP = LimitadorIntentos(_entero_env("LIMITE_LOGIN_IP", 40), 15 * 60)
CHECKOUT_POR_USUARIO = LimitadorIntentos(_entero_env("LIMITE_CHECKOUT", 15), 10 * 60)


# ==========================================
# PUNTAJE DE RIESGO
# ==========================================

def _fecha(valor):
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None) if valor.tzinfo else valor
    return None


def _palabras(texto) -> set:
    return {p for p in str(texto or "").lower().replace(",", " ").split() if len(p) > 2}


def _solo_digitos(texto) -> str:
    return "".join(c for c in str(texto or "") if c.isdigit())


def evaluar_riesgo(database, cliente: dict | None, pedido: dict, configuracion: dict | None = None) -> dict:
    """Calcula el puntaje (0-100) y los motivos. Nunca lanza excepciones."""
    try:
        configuracion = configuracion or configuracion_antifraude(database)
        cliente = _dict(cliente)
        email = pedido.get("cliente_email", "")
        total = float(pedido.get("total") or 0)
        ahora = datetime.now()
        puntaje = 0
        motivos = []

        monto_alto = float(configuracion["monto_alto"])
        creado = _fecha(cliente.get("fecha_registro") or cliente.get("creado_en"))
        cuenta_nueva = bool(creado and ahora - creado < timedelta(days=configuracion["dias_cuenta_nueva"]))
        if total >= monto_alto and cuenta_nueva:
            puntaje += 40
            motivos.append("Cuenta nueva con monto alto")
        elif total >= monto_alto:
            puntaje += 15
            motivos.append("Monto alto")

        desde_pagos = ahora - timedelta(days=7)
        fallidos = database.pagos.count_documents(
            {"cliente_email": email, "estado": "RECHAZADO", "fecha": {"$gte": desde_pagos}}
        )
        if isinstance(fallidos, int) and fallidos >= configuracion["max_pagos_fallidos"]:
            puntaje += 30
            motivos.append(f"{fallidos} pagos rechazados en 7 días")

        ventana = ahora - timedelta(minutes=configuracion["ventana_minutos"])
        recientes = database.pedidos.count_documents({"cliente_email": email, "fecha": {"$gte": ventana}})
        if isinstance(recientes, int) and recientes >= configuracion["max_pedidos_ventana"]:
            puntaje += 25
            motivos.append(f"{recientes} pedidos en {configuracion['ventana_minutos']} minutos")

        nombre_fact = pedido.get("nombre_facturacion")
        if nombre_fact and cliente.get("nombre"):
            if not (_palabras(nombre_fact) & _palabras(cliente.get("nombre"))):
                puntaje += 15
                motivos.append("Nombre de facturación distinto al de la cuenta")
        documento = _solo_digitos(pedido.get("dni_cuit"))
        cuit_cliente = _solo_digitos(cliente.get("cuit"))
        if documento and cuit_cliente and documento != cuit_cliente and documento not in cuit_cliente:
            puntaje += 15
            motivos.append("DNI/CUIT distinto al de la cuenta")

        estado = str(cliente.get("estado_cliente") or "").upper()
        if estado == "MOROSO":
            puntaje += 30
            motivos.append("Cliente moroso")
        if documento and len(documento) >= 7:
            for otro in database.clientes.find({"estado_cliente": "BLOQUEADO"}):
                if not isinstance(otro, dict) or otro.get("email") == email:
                    continue
                if documento in _solo_digitos(otro.get("cuit")) and _solo_digitos(otro.get("cuit")):
                    puntaje += 50
                    motivos.append("DNI/CUIT de un cliente bloqueado")
                    break

        puntaje = min(100, puntaje)
        return {
            "puntaje": puntaje,
            "motivos": motivos,
            "revisar": puntaje >= configuracion["umbral_revision"],
        }
    except Exception:
        return {"puntaje": 0, "motivos": [], "revisar": False}


def marcar_revision(database, pedido_id, motivos: list[str], puntaje: int | None = None):
    """Marca un pedido "para revisar" (no lo bloquea). Tolerante a errores."""
    try:
        from bson import ObjectId
        filtro = {"_id": ObjectId(str(pedido_id))}
        pedido = _dict(database.pedidos.find_one(filtro))
        revision = _dict(pedido.get("revision"))
        previos = [m for m in revision.get("motivos", []) if isinstance(m, str)]
        revision = {
            "estado": "PENDIENTE",
            "fecha": datetime.now(timezone.utc),
            "motivos": previos + [m for m in motivos if m not in previos],
            "puntaje": puntaje if puntaje is not None else revision.get("puntaje", 0),
        }
        database.pedidos.update_one(filtro, {"$set": {"revision": revision}})
        return True
    except Exception:
        return False


# ==========================================
# VERIFICACIÓN DE EMAIL ANTES DEL PRIMER PAGO ONLINE
# ==========================================

def requiere_verificacion_email(database, cliente: dict | None, total: float) -> bool:
    """True solo si: está configurado el monto, hay SMTP para enviar el email,
    la cuenta es nueva sin verificar, el pago supera el monto y nunca pagó online."""
    try:
        from services.email_service import smtp_configurado
        configuracion = configuracion_antifraude(database)
        monto = float(configuracion.get("verificacion_email_monto") or 0)
        cliente = _dict(cliente)
        if monto <= 0 or not smtp_configurado():
            return False
        # Solo cuentas nuevas (creadas desde la Etapa 4) tienen el campo en False.
        if cliente.get("email_verificado") is not False:
            return False
        if float(total or 0) <= monto:
            return False
        pagos_previos = database.pagos.count_documents(
            {"cliente_email": cliente.get("email"), "estado": "APROBADO",
             "medio_pago": "Mercado Pago"}
        )
        return not (isinstance(pagos_previos, int) and pagos_previos > 0)
    except Exception:
        return False


# ==========================================
# SELLO DE INTEGRIDAD DE IMPORTES
# ==========================================

CAMPOS_SELLADOS = ("cliente_email", "subtotal", "descuento", "costo_envio", "total", "medio_pago")


def _clave_sello() -> bytes:
    clave = os.getenv("SELLO_PEDIDOS_SECRET") or os.getenv("JWT_SECRET") or ""
    return clave.encode("utf-8")


def _contenido_sello(pedido: dict) -> bytes:
    datos = {campo: pedido.get(campo) for campo in CAMPOS_SELLADOS}
    for campo in ("subtotal", "descuento", "costo_envio", "total"):
        try:
            datos[campo] = round(float(datos[campo] or 0), 2)
        except (TypeError, ValueError):
            datos[campo] = str(datos[campo])
    datos["items"] = [
        [str(i.get("codigo")), i.get("cantidad"), round(float(i.get("precio") or 0), 2)]
        for i in pedido.get("items", []) if isinstance(i, dict)
    ]
    return json.dumps(datos, sort_keys=True, default=str).encode("utf-8")


def sellar(pedido: dict) -> str | None:
    clave = _clave_sello()
    if not clave:
        return None
    try:
        return hmac.new(clave, _contenido_sello(pedido), hashlib.sha256).hexdigest()
    except Exception:
        return None


def verificar_sello(pedido: dict) -> str:
    """'OK', 'SIN_SELLO' (pedidos anteriores a la Etapa 4) o 'ALTERADO'."""
    sello = pedido.get("sello")
    if not sello:
        return "SIN_SELLO"
    esperado = sellar(pedido)
    if not esperado:
        return "SIN_SELLO"
    return "OK" if hmac.compare_digest(str(sello), esperado) else "ALTERADO"
