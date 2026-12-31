"""Emisión de la factura electrónica de ARCA desde un pedido pagado.

Flujo: el admin confirma los datos del cliente -> se elige A/B/C -> se pide el
último número autorizado -> FECAESolicitar -> se guarda CAE, vencimiento y
número en la factura del pedido (colección ``facturas``) y un resumen en el
pedido (campo ``arca``).

Seguridad ante cortes: si ARCA no responde al pedir el CAE, el número queda
como ``pendiente`` en el pedido y el próximo intento primero lo consulta con
FECompConsultar, para no autorizar dos veces la misma venta.
"""

from datetime import datetime, timedelta

from bson import ObjectId

from database.mongodb import db
from services import arca_service, auditoria_service, factura_service
from services.arca_service import ArcaDatosInvalidos, ArcaError, ArcaSinRespuesta

INTENTOS_NUMERACION = 3
BLOQUEO_VENCE = timedelta(minutes=2)


class ArcaNoConfigurado(ArcaError):
    pass


class PedidoNoFacturable(ArcaError):
    pass


class EmisionEnCurso(ArcaError):
    pass


def _oid(pedido_id):
    try:
        return ObjectId(str(pedido_id))
    except Exception:
        raise PedidoNoFacturable("Pedido inválido")


def _cliente(pedido):
    email = str(pedido.get("cliente_email") or "").strip()
    if not email:
        return {}
    try:
        return db.clientes.find_one({"email": email}) or {}
    except Exception:
        return {}


def receptor_sugerido(pedido: dict, cliente: dict | None = None) -> dict:
    """Datos del cliente para precargar el formulario (el admin los confirma)."""
    cliente = cliente if cliente is not None else _cliente(pedido)
    documento = arca_service.solo_digitos(pedido.get("dni_cuit")) or arca_service.solo_digitos(cliente.get("cuit"))
    condicion = str(cliente.get("condicion_iva") or "").upper()
    if documento and len(documento) == 11 and arca_service.cuit_valido(documento):
        doc_tipo = "CUIT"
        if condicion not in arca_service.CONDICIONES_RECEPTOR:
            condicion = "RESPONSABLE_INSCRIPTO" if cliente.get("tipo") == "B2B" else "CONSUMIDOR_FINAL"
    elif documento and 6 <= len(documento) <= 9:
        doc_tipo = "DNI"
        condicion = "CONSUMIDOR_FINAL"
    else:
        doc_tipo = "SIN_IDENTIFICAR"
        documento = ""
        condicion = "CONSUMIDOR_FINAL"
    nombre = (
        pedido.get("nombre_facturacion")
        or (cliente.get("empresa") if cliente.get("tipo") == "B2B" else "")
        or cliente.get("nombre")
        or ""
    )
    domicilio = pedido.get("direccion_facturacion") or ", ".join(
        x for x in (cliente.get("direccion"), cliente.get("localidad"), cliente.get("provincia")) if x
    )
    return {
        "condicion_iva_receptor": condicion,
        "doc_tipo": doc_tipo,
        "doc_nro": documento,
        "nombre": str(nombre or "")[:200],
        "domicilio": str(domicilio or "")[:300],
    }


def _alicuota_guardada(item):
    for campo in ("iva", "alicuota_iva", "alicuota"):
        valor = item.get(campo)
        if valor is not None and not (isinstance(valor, str) and not valor.strip()):
            return valor
    return None


def renglones_fiscales(pedido: dict) -> list[dict]:
    """Renglones del pedido con su importe final (con IVA) y su alícuota.

    La alícuota sale del renglón si el pedido la guardó; si no, del producto
    (por código, aunque esté dado de baja); si tampoco, 21 %.
    """
    items = [i for i in (pedido.get("items") or []) if isinstance(i, dict)]
    faltan = sorted({str(i.get("codigo")) for i in items if _alicuota_guardada(i) is None and i.get("codigo")})
    por_codigo = {}
    if faltan:
        try:
            for producto in db.productos.find({"codigo": {"$in": faltan}}, {"codigo": 1, "iva": 1}):
                por_codigo[str(producto.get("codigo"))] = producto.get("iva")
        except Exception:
            por_codigo = {}
    renglones = []
    for item in items:
        alicuota = _alicuota_guardada(item)
        if alicuota is None:
            alicuota = por_codigo.get(str(item.get("codigo")))
        try:
            importe = float(item.get("subtotal") or 0) - float(item.get("descuento_especial") or 0)
        except (TypeError, ValueError):
            importe = 0
        renglones.append({"codigo": str(item.get("codigo") or ""), "importe": max(importe, 0),
                          "alicuota": alicuota})
    return renglones


def importes_pedido(pedido: dict, letra: str) -> dict:
    """Importes fiscales del pedido (IVA discriminado por alícuota en A y B)."""
    renglones = renglones_fiscales(pedido) if letra in ("A", "B") else None
    return arca_service.calcular_importes(
        pedido.get("total", 0), letra, renglones, pedido.get("costo_envio") or 0
    )


def _verificar_pedido(pedido):
    if not pedido:
        raise PedidoNoFacturable("Pedido no encontrado")
    if pedido.get("estado") == "CANCELADO":
        raise PedidoNoFacturable("No se puede facturar un pedido cancelado")
    # admin-hoy: una venta a cuenta corriente también se factura (se cobra después).
    if pedido.get("estado_pago") not in ("APROBADO", "CUENTA_CORRIENTE"):
        raise PedidoNoFacturable("Solo se puede facturar un pedido pagado o a cuenta corriente")


def _publica(factura):
    if not factura:
        return None
    factura = dict(factura)
    if "_id" in factura:
        factura["_id"] = str(factura["_id"])
    return factura


def factura_emitida(pedido_id):
    factura = db.facturas.find_one({"pedido_id": str(pedido_id)})
    return factura if factura and factura.get("cae") else None


def previa(pedido_id, config=None) -> dict:
    """Lo que el panel necesita para mostrar el botón y el formulario."""
    config = config or arca_service.leer_configuracion()
    estado = arca_service.estado_publico(config)
    pedido = db.pedidos.find_one({"_id": _oid(pedido_id)})
    if not pedido:
        raise PedidoNoFacturable("Pedido no encontrado")
    emitida = factura_emitida(pedido_id)
    receptor = receptor_sugerido(pedido)
    salida = {
        "arca": estado,
        "factura": _publica(emitida),
        "receptor": receptor,
        "facturable": pedido.get("estado_pago") in ("APROBADO", "CUENTA_CORRIENTE") and pedido.get("estado") != "CANCELADO",
        "pendiente_verificar": (pedido.get("arca") or {}).get("estado") == "VERIFICAR",
        "ultimo_error": (pedido.get("arca") or {}).get("error"),
    }
    if config["configurado"]:
        letra = arca_service.tipo_comprobante(config["condicion_iva"], receptor["condicion_iva_receptor"])
        importes = importes_pedido(pedido, letra)
        salida["letra"] = letra
        salida["importes"] = arca_service.importes_serializables(importes)
    return salida


def _tomar_bloqueo(oid) -> bool:
    ahora = datetime.now()
    resultado = db.pedidos.update_one(
        {
            "_id": oid,
            "$or": [
                {"arca.estado": {"$ne": "EMITIENDO"}},
                {"arca.desde": {"$lt": ahora - BLOQUEO_VENCE}},
            ],
        },
        {"$set": {"arca.estado": "EMITIENDO", "arca.desde": ahora}},
    )
    return bool(getattr(resultado, "matched_count", 0))


def _guardar_estado(oid, estado, **datos):
    cambios = {"arca.estado": estado, "arca.desde": None, "arca.fecha": datetime.now()}
    for clave, valor in datos.items():
        cambios[f"arca.{clave}"] = valor
    db.pedidos.update_one({"_id": oid}, {"$set": cambios})


def emitir(pedido_id, datos_receptor: dict, usuario=None, config=None) -> dict:
    """Emite la factura electrónica. Devuelve {"ya_emitida": bool, "factura": {...}}."""
    config = config or arca_service.leer_configuracion()
    if not config["configurado"]:
        raise ArcaNoConfigurado(arca_service.MENSAJE_SIN_CONFIGURAR)

    oid = _oid(pedido_id)
    pedido_id = str(oid)
    pedido = db.pedidos.find_one({"_id": oid})
    _verificar_pedido(pedido)

    existente = factura_emitida(pedido_id)
    if existente:
        return {"ya_emitida": True, "factura": _publica(existente)}

    # Validaciones locales antes de tocar ARCA.
    condicion = str(datos_receptor.get("condicion_iva_receptor") or "CONSUMIDOR_FINAL").upper()
    doc_tipo = arca_service.DOC_TIPOS.get(str(datos_receptor.get("doc_tipo") or "SIN_IDENTIFICAR").upper())
    if doc_tipo is None:
        raise ArcaDatosInvalidos("Tipo de documento inválido (CUIT, CUIL, DNI o sin identificar)")
    letra = arca_service.tipo_comprobante(config["condicion_iva"], condicion)
    doc_nro = arca_service.validar_receptor(letra, doc_tipo, datos_receptor.get("doc_nro"), condicion)
    importes = importes_pedido(pedido, letra)
    cbte_tipo = arca_service.TIPOS_COMPROBANTE[letra]

    if not _tomar_bloqueo(oid):
        raise EmisionEnCurso("Ya se está emitiendo la factura de este pedido; esperá unos segundos")

    pendiente = (pedido.get("arca") or {}).get("pendiente")
    try:
        ticket = arca_service.obtener_ticket(config, db)
        autorizado = None
        recuperada = False

        # 1) Un intento anterior quedó sin respuesta: ¿ARCA lo autorizó? Si sí, esa es la
        #    factura del pedido (con los datos de aquel intento), aunque hoy se elijan otros.
        if pendiente and pendiente.get("pto_vta") == config["pto_vta"]:
            tipo_previo = int(pendiente["cbte_tipo"])
            consulta = arca_service.consultar_comprobante(config, ticket, tipo_previo, int(pendiente["numero"]))
            if consulta:
                cbte_tipo = tipo_previo
                letra = arca_service.LETRA_POR_TIPO[cbte_tipo]
                importes = importes_pedido(pedido, letra)
                condicion = pendiente.get("condicion_iva") or condicion
                doc_tipo = int(pendiente.get("doc_tipo") or doc_tipo)
                doc_nro = str(pendiente.get("doc_nro") or arca_service.solo_digitos(consulta.get("doc_nro")) or "0")
                datos_receptor = {**datos_receptor, **(pendiente.get("receptor") or {})}
                autorizado = {**consulta, "numero": int(pendiente["numero"]), "observaciones": []}
                recuperada = True

        # 2) Pedir CAE con el próximo número (reintenta si otro lo usó antes).
        intento = 0
        while autorizado is None:
            intento += 1
            numero = arca_service.ultimo_autorizado(config, ticket, cbte_tipo) + 1
            fecha = arca_service.fecha_hoy()
            detalle = arca_service.armar_detalle(numero, fecha, doc_tipo, doc_nro, importes, letra, condicion)
            try:
                autorizado = arca_service.solicitar_cae(config, ticket, cbte_tipo, detalle)
                autorizado.setdefault("fecha", fecha)
                autorizado["numero"] = autorizado.get("numero") or numero
            except ArcaSinRespuesta:
                _guardar_estado(
                    oid, "VERIFICAR",
                    pendiente={"cbte_tipo": cbte_tipo, "pto_vta": config["pto_vta"], "numero": numero,
                               "total": float(importes["total"]), "doc_tipo": doc_tipo, "doc_nro": doc_nro,
                               "condicion_iva": condicion, "fecha": fecha,
                               "receptor": {"nombre": str(datos_receptor.get("nombre") or "")[:200],
                                            "domicilio": str(datos_receptor.get("domicilio") or "")[:300]}},
                    error="ARCA no respondió al pedir el CAE",
                )
                raise ArcaSinRespuesta(
                    "ARCA no respondió. Volvé a tocar Emitir: primero se verifica si la factura quedó "
                    "autorizada, para no duplicarla."
                )
            except ArcaError as error:
                codigos = {m.get("codigo") for m in error.errores + error.observaciones}
                if arca_service.ERROR_NUMERO_NO_CORRELATIVO in codigos and intento < INTENTOS_NUMERACION:
                    continue
                raise
    except ArcaSinRespuesta:
        raise
    except ArcaError as error:
        datos_error = {"error": error.mensaje}
        if pendiente:
            datos_error["pendiente"] = pendiente
        _guardar_estado(oid, "VERIFICAR" if pendiente else "ERROR", **datos_error)
        raise
    except Exception as error:
        _guardar_estado(oid, "ERROR", error=f"Error inesperado: {type(error).__name__}")
        raise ArcaError("No se pudo emitir la factura (error inesperado). Probá de nuevo.")

    factura = _guardar_factura(pedido, config, letra, cbte_tipo, autorizado, importes, condicion,
                               doc_tipo, doc_nro, datos_receptor, usuario)
    _guardar_estado(
        oid, "EMITIDA",
        pendiente=None, error=None,
        letra=letra, cbte_tipo=cbte_tipo, punto_venta=config["pto_vta"], numero=factura["numero_comprobante"],
        numero_fiscal=factura["numero_fiscal"], cae=factura["cae"], cae_vencimiento=factura["cae_vencimiento"],
        ambiente=factura["ambiente"],
    )
    _recordar_condicion(pedido, condicion, doc_tipo, doc_nro)
    auditoria_service.registrar(
        db, usuario, "factura", "emitir_arca", pedido_id,
        extra={"letra": letra, "numero": factura["numero_fiscal"], "cae": factura["cae"],
               "total": float(importes["total"]), "ambiente": factura["ambiente"], "recuperada": recuperada},
        sensible=True,
    )
    return {"ya_emitida": False, "recuperada": recuperada, "factura": _publica(factura)}


def _guardar_factura(pedido, config, letra, cbte_tipo, autorizado, importes, condicion,
                     doc_tipo, doc_nro, datos_receptor, usuario):
    pedido_id = str(pedido["_id"])
    base = factura_service.crear_factura(pedido_id)  # comprobante interno (o el que ya existía)
    if not base:
        raise ArcaError("No se pudo registrar la factura del pedido")
    numero = int(autorizado["numero"])
    fecha = autorizado.get("fecha") or arca_service.fecha_hoy()
    fiscal = {
        "valida_fiscal": config["produccion"],
        "leyenda": "" if config["produccion"] else "HOMOLOGACIÓN: comprobante de prueba, sin validez fiscal",
        "tipo_comprobante": "FACTURA_ELECTRONICA",
        "letra": letra,
        "cbte_tipo": cbte_tipo,
        "punto_venta": config["pto_vta"],
        "numero_comprobante": numero,
        "numero_fiscal": arca_service.numero_formateado(config["pto_vta"], numero),
        "cae": autorizado["cae"],
        "cae_vencimiento": autorizado.get("cae_vencimiento", ""),
        "fecha_comprobante": fecha,
        "ambiente": "PRODUCCION" if config["produccion"] else "HOMOLOGACION",
        "importes_fiscales": arca_service.importes_serializables(importes),
        "receptor": {
            "condicion_iva": condicion,
            "condicion_iva_texto": arca_service.NOMBRES_CONDICION.get(condicion, condicion),
            "doc_tipo": doc_tipo,
            "doc_tipo_texto": arca_service.NOMBRES_DOC.get(doc_tipo, ""),
            "doc_nro": doc_nro,
            "nombre": str(datos_receptor.get("nombre") or "")[:200],
            "domicilio": str(datos_receptor.get("domicilio") or "")[:300],
        },
        "emisor": {
            "cuit": config["cuit"],
            "razon_social": config["razon_social"],
            "nombre_fantasia": config.get("nombre_fantasia", ""),
            "condicion_iva": config["condicion_iva"],
            "condicion_iva_texto": arca_service.NOMBRES_CONDICION.get(config["condicion_iva"], ""),
            "domicilio": config["domicilio"],
            "iibb": config["iibb"],
            "inicio_actividades": config["inicio_actividades"],
        },
        "observaciones_arca": autorizado.get("observaciones") or [],
        "qr_url": arca_service.url_qr(
            fecha=fecha, cuit=config["cuit"], pto_vta=config["pto_vta"], cbte_tipo=cbte_tipo,
            numero=numero, total=importes["total"], doc_tipo=doc_tipo, doc_nro=doc_nro, cae=autorizado["cae"],
        ),
        "emitida_en": datetime.now(),
        "emitida_por": auditoria_service._usuario(usuario) if usuario else "",
    }
    db.facturas.update_one({"pedido_id": pedido_id}, {"$set": fiscal})
    return {**base, **fiscal}


def _recordar_condicion(pedido, condicion, doc_tipo, doc_nro):
    """Guarda la condición IVA en la ficha del cliente para precargarla la próxima vez."""
    email = str(pedido.get("cliente_email") or "").strip()
    if not email or doc_tipo != 80:
        return
    try:
        db.clientes.update_one({"email": email}, {"$set": {"condicion_iva": condicion}})
    except Exception:
        pass
