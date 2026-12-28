"""Corridas de sincronización con proveedores.

- Actualiza las OFERTAS del proveedor (precio, costo, stock, disponibilidad).
- Nunca cambia el precio público salvo que el administrador active
  "actualizar precios automáticamente" (apagado por defecto). Apagado, solo
  marca la diferencia en la oferta para revisarla.
- Una sola corrida a la vez (bloqueo de 30 minutos por corrida colgada).
"""

from datetime import datetime, timedelta, timezone

from bson import ObjectId

from services import auditoria_service
from services.margen_service import base_y_coeficiente, redondear
from services.sincronizacion.base import BloqueoAntibot, ErrorConector, LimiteDeTasa

CONFIG_ID = "sincronizacion"
CONFIG_POR_DEFECTO = {
    "actualizar_precios_automaticamente": False,
    "umbral_diferencia_pct": 1.0,
}
BLOQUEO_MINUTOS = 30


def _ahora():
    return datetime.now(timezone.utc)


def leer_configuracion(database) -> dict:
    try:
        guardada = database.configuracion.find_one({"_id": CONFIG_ID}) or {}
    except Exception:
        guardada = {}
    config = dict(CONFIG_POR_DEFECTO)
    for clave in CONFIG_POR_DEFECTO:
        if clave in guardada:
            config[clave] = guardada[clave]
    config["actualizar_precios_automaticamente"] = bool(config["actualizar_precios_automaticamente"])
    try:
        config["umbral_diferencia_pct"] = max(0.0, float(config["umbral_diferencia_pct"]))
    except (TypeError, ValueError):
        config["umbral_diferencia_pct"] = 1.0
    return config


def iniciar_corrida(database, conector_nombre: str, usuario: str) -> str | None:
    """Crea la corrida EN_CURSO. Devuelve None si ya hay otra en curso."""
    limite = _ahora() - timedelta(minutes=BLOQUEO_MINUTOS)
    if database.sincronizaciones.find_one({"estado": "EN_CURSO", "inicio": {"$gte": limite}}):
        return None
    database.sincronizaciones.update_many(
        {"estado": "EN_CURSO", "inicio": {"$lt": limite}},
        {"$set": {"estado": "ABANDONADA", "fin": _ahora()}},
    )
    resultado = database.sincronizaciones.insert_one({
        "conector": conector_nombre,
        "estado": "EN_CURSO",
        "inicio": _ahora(),
        "usuario": usuario,
        "revisadas": 0,
        "actualizadas": 0,
        "diferencias": 0,
        "precios_actualizados": 0,
        "no_encontradas": 0,
        "errores": [],
    })
    return str(resultado.inserted_id)


def ofertas_del_conector(database, conector_nombre: str, maximo: int) -> list[dict]:
    proveedores = [
        str(p["_id"]) for p in database.proveedores.find(
            {"conector": conector_nombre, "activo": {"$ne": False}}, {"_id": 1}
        )
    ]
    if not proveedores:
        return []
    cursor = database.ofertas_proveedor.find(
        {"proveedor_id": {"$in": proveedores}, "activo": {"$ne": False}}
    ).sort("sync.fecha", 1).limit(maximo)  # primero las que hace más que no se revisan
    return list(cursor)


def _base_esperada(producto: dict, precio_sin_iva: float) -> float:
    try:
        iva = float(producto.get("iva", 21) or 0)
    except (TypeError, ValueError):
        iva = 21.0
    return round(precio_sin_iva * (1 + iva / 100), 2)


def procesar_oferta(database, oferta: dict, resultado, config: dict, contadores: dict) -> None:
    ahora = _ahora()
    sync = {
        "fecha": ahora,
        "encontrado": resultado.encontrado,
        "error": resultado.error,
    }
    cambios: dict = {"sync": sync}
    if not resultado.encontrado:
        contadores["no_encontradas"] += 1
        database.ofertas_proveedor.update_one({"_id": oferta["_id"]}, {"$set": cambios})
        return

    if resultado.precio is not None:
        cambios["precio"] = resultado.precio
    if resultado.costo is not None:
        cambios["costo"] = resultado.costo
    if resultado.stock is not None:
        cambios["stock"] = resultado.stock
    if resultado.disponibilidad:
        cambios["disponibilidad"] = resultado.disponibilidad
    if resultado.link and not oferta.get("link"):
        cambios["link"] = resultado.link
    cambios["actualizado_en"] = ahora
    cambios["origen_actualizacion"] = "sincronizacion"

    producto = database.productos.find_one({"codigo": oferta.get("producto_codigo")})
    if producto and resultado.precio is not None:
        base_actual, coeficiente = base_y_coeficiente(producto)
        base_nueva = _base_esperada(producto, resultado.precio)
        if base_actual:
            diferencia = round((base_nueva / base_actual - 1) * 100, 2)
            sync["precio_base_actual"] = base_actual
            sync["precio_base_sugerido"] = base_nueva
            sync["diferencia_pct"] = diferencia
            if abs(diferencia) >= config["umbral_diferencia_pct"]:
                contadores["diferencias"] += 1
                sync["diferencia_pendiente"] = True
                if config["actualizar_precios_automaticamente"] and producto.get("activo", True):
                    nuevo = redondear(base_nueva * coeficiente, "peso")
                    database.productos.update_one(
                        {"codigo": producto["codigo"]},
                        {"$set": {"precio_base": base_nueva, "precio": nuevo}},
                    )
                    auditoria_service.registrar(
                        database, "sincronizacion", "precio", "sincronizacion_automatica",
                        producto["codigo"],
                        {"precio_base": producto.get("precio_base"), "precio": producto.get("precio")},
                        {"precio_base": base_nueva, "precio": nuevo},
                    )
                    sync["diferencia_pendiente"] = False
                    sync["precio_actualizado"] = True
                    contadores["precios_actualizados"] += 1

    database.ofertas_proveedor.update_one({"_id": oferta["_id"]}, {"$set": cambios})
    contadores["actualizadas"] += 1


def ejecutar_corrida(database, corrida_id: str, conector) -> dict:
    contadores = {"revisadas": 0, "actualizadas": 0, "diferencias": 0,
                  "precios_actualizados": 0, "no_encontradas": 0}
    errores: list[str] = []
    estado = "OK"
    config = leer_configuracion(database)
    try:
        ofertas = ofertas_del_conector(database, conector.nombre, getattr(conector, "maximo_por_corrida", 50))
        if ofertas:
            conector.iniciar_sesion()
        for oferta in ofertas:
            contadores["revisadas"] += 1
            try:
                resultado = conector.consultar(oferta)
            except (BloqueoAntibot, LimiteDeTasa):
                raise
            except ErrorConector as error:
                errores.append(f"{oferta.get('sku_proveedor') or oferta.get('producto_codigo')}: {error}")
                continue
            procesar_oferta(database, oferta, resultado, config, contadores)
    except BloqueoAntibot as error:
        estado = "FRENADA_ANTIBOT"
        errores.append(str(error))
    except LimiteDeTasa as error:
        estado = "FRENADA_LIMITE"
        errores.append(str(error))
    except ErrorConector as error:
        estado = "ERROR"
        errores.append(str(error))
    except Exception as error:  # nunca dejar la corrida colgada
        estado = "ERROR"
        errores.append(f"Error inesperado: {type(error).__name__}")
    finally:
        try:
            conector.cerrar()
        except Exception:
            pass

    if estado == "OK" and errores:
        estado = "OK_CON_ERRORES"
    resumen = {**contadores, "estado": estado, "errores": errores[:50], "fin": _ahora(),
               "actualizar_precios_automaticamente": config["actualizar_precios_automaticamente"]}
    database.sincronizaciones.update_one({"_id": ObjectId(corrida_id)}, {"$set": resumen})
    return resumen
