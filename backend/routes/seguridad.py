"""Etapa 4: pagos y seguridad.

- Tienda: medios de pago disponibles, datos de transferencia, subida del
  comprobante y verificación de email.
- Administración: configuración de medios y antifraude, pedidos en revisión
  (aprobar/cancelar), comprobantes, cuentas corrientes, acciones sensibles,
  ajuste de importes con motivo e integridad de pedidos.

Todo queda apagado o igual que antes mientras no se configure.
"""

import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

from bson import Binary, ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services import auditoria_service, medios_pago_service, seguridad_service
from services.email_service import enviar_email, smtp_configurado
from services.pedido_service import devolver_stock_pedido
from services.security_service import obtener_usuario_actual, verificar_admin, verificar_propietario_o_admin

logger = logging.getLogger(__name__)

router_tienda = APIRouter(tags=["Pagos y seguridad"])
router_admin = APIRouter(prefix="/seguridad", tags=["Pagos y seguridad (admin)"],
                         dependencies=[Depends(verificar_admin)])

MOTIVO_MINIMO = 5
MAX_COMPROBANTE = 5 * 1024 * 1024
TIPOS_COMPROBANTE = {
    b"%PDF": ("application/pdf", "pdf"),
    b"\x89PNG": ("image/png", "png"),
    b"\xff\xd8\xff": ("image/jpeg", "jpg"),
    b"RIFF": ("image/webp", "webp"),
}


def _ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _oid(valor: str) -> ObjectId:
    try:
        return ObjectId(str(valor))
    except Exception as error:
        raise HTTPException(status_code=400, detail="ID inválido") from error


def _motivo(texto: str | None) -> str:
    motivo = (texto or "").strip()
    if len(motivo) < MOTIVO_MINIMO:
        raise HTTPException(status_code=400, detail="Indicá el motivo (mínimo 5 caracteres). Queda en Auditoría.")
    return motivo[:500]


def _pedido(pedido_id: str) -> dict:
    pedido = db.pedidos.find_one({"_id": _oid(pedido_id)})
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    return pedido


def _serializar(documento: dict) -> dict:
    resultado = {}
    for clave, valor in documento.items():
        if isinstance(valor, ObjectId):
            valor = str(valor)
        elif isinstance(valor, datetime):
            valor = valor.isoformat()
        elif isinstance(valor, dict):
            valor = _serializar(valor)
        resultado[clave] = valor
    return resultado


# ==========================================
# TIENDA: MEDIOS DE PAGO
# ==========================================

@router_tienda.get("/pagos/metodos")
def metodos_de_pago(usuario: dict = Depends(obtener_usuario_actual)):
    cliente = db.clientes.find_one({"email": usuario["email"]})
    cliente = cliente if isinstance(cliente, dict) else None
    cuenta = medios_pago_service.cuenta_corriente_de(cliente)
    return {
        "metodos": medios_pago_service.medios_disponibles(db, cliente),
        "cuenta_corriente": cuenta if cuenta["habilitada"] else None,
    }


@router_tienda.get("/pagos/transferencia/{pedido_id}")
def datos_transferencia_pedido(pedido_id: str, usuario: dict = Depends(obtener_usuario_actual)):
    pedido = _pedido(pedido_id)
    verificar_propietario_o_admin(pedido.get("cliente_email", ""), usuario)
    if pedido.get("medio_pago") != "TRANSFERENCIA":
        raise HTTPException(status_code=409, detail="El pedido no es por transferencia.")
    comprobante = pedido.get("comprobante") or {}
    return {
        "pedido_id": pedido_id,
        "total": pedido.get("total", 0),
        "estado_pago": pedido.get("estado_pago", "PENDIENTE"),
        "datos": medios_pago_service.datos_transferencia(db),
        "comprobante": _serializar({k: v for k, v in comprobante.items() if k != "archivo_id"}) if comprobante else None,
    }


def _tipo_archivo(contenido: bytes):
    for firma, tipo in TIPOS_COMPROBANTE.items():
        if contenido.startswith(firma):
            if firma == b"RIFF" and contenido[8:12] != b"WEBP":
                continue
            return tipo
    return None


@router_tienda.post("/pagos/comprobante/{pedido_id}")
async def subir_comprobante(pedido_id: str, archivo: UploadFile = File(...),
                            usuario: dict = Depends(obtener_usuario_actual)):
    pedido = _pedido(pedido_id)
    verificar_propietario_o_admin(pedido.get("cliente_email", ""), usuario)
    if pedido.get("medio_pago") != "TRANSFERENCIA":
        raise HTTPException(status_code=409, detail="El comprobante es solo para pedidos por transferencia.")
    if pedido.get("estado_pago") == "APROBADO":
        raise HTTPException(status_code=409, detail="El pedido ya está pagado.")
    if pedido.get("estado") in {"CANCELADO", "RECHAZADO"}:
        raise HTTPException(status_code=409, detail="El pedido está cancelado.")

    contenido = await archivo.read(MAX_COMPROBANTE + 1)
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")
    if len(contenido) > MAX_COMPROBANTE:
        raise HTTPException(status_code=413, detail="El comprobante supera 5 MB.")
    tipo = _tipo_archivo(contenido)
    if not tipo:
        raise HTTPException(status_code=415, detail="Subí el comprobante en PDF, JPG, PNG o WEBP.")

    anterior = pedido.get("comprobante") or {}
    if (anterior.get("cantidad") or 0) >= 5:
        raise HTTPException(status_code=429, detail="Ya subiste varios comprobantes. Escribinos por WhatsApp.")

    nombre = os.path.basename(archivo.filename or f"comprobante.{tipo[1]}")[:120]
    guardado = db.comprobantes.insert_one({
        "pedido_id": str(pedido_id),
        "cliente_email": pedido.get("cliente_email", ""),
        "nombre": nombre,
        "tipo": tipo[0],
        "tamano": len(contenido),
        "sha256": hashlib.sha256(contenido).hexdigest(),
        "contenido": Binary(contenido),
        "fecha": _ahora(),
        "subido_por": usuario.get("email", ""),
    })
    db.pedidos.update_one({"_id": pedido["_id"]}, {"$set": {"comprobante": {
        "archivo_id": str(guardado.inserted_id),
        "nombre": nombre,
        "tipo": tipo[0],
        "fecha": _ahora(),
        "estado": "RECIBIDO",
        "cantidad": int(anterior.get("cantidad") or 0) + 1,
    }}})
    return {"ok": True, "mensaje": "Recibimos tu comprobante. Te avisamos cuando confirmemos el pago."}


@router_tienda.get("/pagos/comprobante/{pedido_id}/archivo")
def descargar_comprobante(pedido_id: str, usuario: dict = Depends(obtener_usuario_actual)):
    pedido = _pedido(pedido_id)
    verificar_propietario_o_admin(pedido.get("cliente_email", ""), usuario)
    comprobante = pedido.get("comprobante") or {}
    if not comprobante.get("archivo_id"):
        raise HTTPException(status_code=404, detail="El pedido no tiene comprobante.")
    archivo = db.comprobantes.find_one({"_id": _oid(comprobante["archivo_id"])})
    if not archivo:
        raise HTTPException(status_code=404, detail="Comprobante no encontrado.")
    return Response(
        content=bytes(archivo.get("contenido") or b""),
        media_type=archivo.get("tipo", "application/octet-stream"),
        headers={
            "Content-Disposition": f'inline; filename="comprobante-{pedido_id}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


# ==========================================
# TIENDA: VERIFICACIÓN DE EMAIL
# ==========================================

VIGENCIA_VERIFICACION = timedelta(hours=24)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def preparar_verificacion(email: str) -> str | None:
    """Crea un token (máx. 3 por hora) y devuelve el enlace, o None si no corresponde."""
    if not smtp_configurado():
        return None
    ahora = _ahora()
    recientes = db.email_verificaciones.count_documents(
        {"email": email, "creado": {"$gte": ahora - timedelta(hours=1)}}
    )
    if isinstance(recientes, int) and recientes >= 3:
        return None
    token = secrets.token_urlsafe(32)
    db.email_verificaciones.insert_one({
        "email": email, "token_hash": _hash(token), "creado": ahora,
        "expira": ahora + VIGENCIA_VERIFICACION, "usado": False,
    })
    base = os.getenv("FRONTEND_PUBLIC_URL", "http://localhost:3000").rstrip("/")
    return f"{base}/verificar-email?token={token}"


def enviar_verificacion(email: str, enlace: str):
    texto = (
        "Hola,\n\nPara confirmar tu email en Distribuidora R.A.P.E.L abrí este enlace "
        f"(vence en 24 horas):\n\n{enlace}\n\nSi no fuiste vos, ignorá este mensaje.\n"
    )
    try:
        enviar_email(email, "Confirmá tu email - R.A.P.E.L", texto)
    except Exception:
        logger.exception("No se pudo enviar el email de verificación.")


@router_tienda.post("/auth/verificar-email/enviar")
def solicitar_verificacion(tareas: BackgroundTasks, usuario: dict = Depends(obtener_usuario_actual)):
    cliente = db.clientes.find_one({"email": usuario["email"]}) or {}
    if cliente.get("email_verificado") is not False:
        return {"ok": True, "verificado": True, "mensaje": "Tu email ya está verificado."}
    if not smtp_configurado():
        raise HTTPException(status_code=503, detail="La verificación por email no está disponible.")
    enlace = preparar_verificacion(usuario["email"])
    if enlace:
        tareas.add_task(enviar_verificacion, usuario["email"], enlace)
    return {"ok": True, "verificado": False,
            "mensaje": "Te enviamos un enlace para verificar tu email. Revisá también la carpeta de spam."}


class ConfirmarEmail(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=200)


@router_tienda.post("/auth/verificar-email/confirmar")
def confirmar_verificacion(datos: ConfirmarEmail):
    ahora = _ahora()
    registro = db.email_verificaciones.find_one(
        {"token_hash": _hash(datos.token), "usado": False, "expira": {"$gt": ahora}}
    )
    if not registro:
        raise HTTPException(status_code=400, detail="El enlace no es válido o ya venció. Pedí uno nuevo.")
    db.email_verificaciones.update_one({"_id": registro["_id"]}, {"$set": {"usado": True, "usado_en": ahora}})
    db.clientes.update_one({"email": registro["email"]},
                           {"$set": {"email_verificado": True, "email_verificado_en": ahora}})
    return {"ok": True, "mensaje": "¡Listo! Tu email quedó verificado."}


# ==========================================
# ADMIN: CONFIGURACIÓN
# ==========================================

class ActualizarSeguridad(BaseModel):
    model_config = ConfigDict(extra="forbid")
    medios: dict | None = None
    antifraude: dict | None = None


@router_admin.get("/configuracion")
def ver_configuracion():
    from services.mercadopago_service import mp_configurado
    return {
        "medios": medios_pago_service.configuracion_medios(db),
        "antifraude": seguridad_service.configuracion_antifraude(db),
        "mercadopago_configurado": mp_configurado(),
        "webhook_configurado": bool(os.getenv("MP_WEBHOOK_SECRET") or os.getenv("MERCADOPAGO_WEBHOOK_SECRET")),
        "email_configurado": smtp_configurado(),
    }


@router_admin.patch("/configuracion")
def actualizar_configuracion(datos: ActualizarSeguridad, usuario: dict = Depends(verificar_admin)):
    if datos.medios is None and datos.antifraude is None:
        raise HTTPException(status_code=400, detail="No se envió ningún cambio.")
    if datos.medios is not None:
        antes, despues = medios_pago_service.guardar_configuracion_medios(db, datos.medios, usuario.get("email", ""))
        auditoria_service.registrar(db, usuario, "medios_pago", "configurar", "medios_pago",
                                    antes, despues, sensible=True)
    if datos.antifraude is not None:
        try:
            antes, despues = seguridad_service.guardar_configuracion_antifraude(
                db, datos.antifraude, usuario.get("email", ""))
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        auditoria_service.registrar(db, usuario, "antifraude", "configurar", "antifraude",
                                    antes, despues, sensible=True)
    return ver_configuracion()


# ==========================================
# ADMIN: PEDIDOS EN REVISIÓN (ANTIFRAUDE)
# ==========================================

def _fila_pedido(pedido: dict) -> dict:
    fila = {k: pedido.get(k) for k in (
        "cliente_email", "fecha", "total", "medio_pago", "estado", "estado_pago",
        "riesgo", "revision", "comprobante", "nombre_facturacion", "dni_cuit")}
    fila["_id"] = str(pedido["_id"])
    fila["integridad"] = seguridad_service.verificar_sello(pedido)
    if isinstance(fila.get("comprobante"), dict):
        fila["comprobante"] = {k: v for k, v in fila["comprobante"].items() if k != "archivo_id"}
    return _serializar(fila)


@router_admin.get("/revision")
def pedidos_en_revision(estado: str = Query(default="PENDIENTE", max_length=20)):
    filtro = {"revision.estado": estado.upper()}
    pedidos = db.pedidos.find(filtro).sort("fecha", -1).limit(200)
    return [_fila_pedido(p) for p in pedidos]


class DecisionRevision(BaseModel):
    motivo: str = Field(min_length=1, max_length=500)


@router_admin.post("/pedidos/{pedido_id}/aprobar")
def aprobar_revision(pedido_id: str, datos: DecisionRevision, usuario: dict = Depends(verificar_admin)):
    motivo = _motivo(datos.motivo)
    pedido = _pedido(pedido_id)
    revision = pedido.get("revision") or {}
    if revision.get("estado") != "PENDIENTE":
        raise HTTPException(status_code=409, detail="El pedido no está pendiente de revisión.")
    nueva = dict(revision, estado="APROBADO", resuelto_por=usuario.get("email", ""),
                 resuelto_en=_ahora(), motivo_resolucion=motivo)
    db.pedidos.update_one({"_id": pedido["_id"]}, {"$set": {"revision": nueva}})
    auditoria_service.registrar(db, usuario, "antifraude", "aprobar_revision", pedido_id,
                                {"revision": revision.get("estado")}, {"revision": "APROBADO"},
                                motivo=motivo, sensible=True)
    return {"ok": True, "revision": "APROBADO"}


@router_admin.post("/pedidos/{pedido_id}/cancelar")
def cancelar_revision(pedido_id: str, datos: DecisionRevision, usuario: dict = Depends(verificar_admin)):
    motivo = _motivo(datos.motivo)
    pedido = _pedido(pedido_id)
    if pedido.get("estado_pago") == "APROBADO":
        raise HTTPException(
            status_code=409,
            detail="El pedido ya está pagado: primero devolvé el dinero desde Mercado Pago o el banco.")
    revision = pedido.get("revision") or {}
    nueva = dict(revision, estado="CANCELADO", resuelto_por=usuario.get("email", ""),
                 resuelto_en=_ahora(), motivo_resolucion=motivo)
    resultado = db.pedidos.update_one(
        {"_id": pedido["_id"], "estado": {"$ne": "CANCELADO"}, "estado_pago": {"$ne": "APROBADO"}},
        {"$set": {"estado": "CANCELADO", "revision": nueva}},
    )
    if getattr(resultado, "modified_count", 0):
        devolver_stock_pedido(pedido_id)
        medios_pago_service.liberar_cuenta_corriente(db, pedido)
    auditoria_service.registrar(db, usuario, "antifraude", "cancelar_por_revision", pedido_id,
                                {"estado": pedido.get("estado")}, {"estado": "CANCELADO"},
                                motivo=motivo, sensible=True)
    return {"ok": True, "estado": "CANCELADO"}


# ==========================================
# ADMIN: COMPROBANTES DE TRANSFERENCIA
# ==========================================

@router_admin.get("/comprobantes")
def comprobantes_pendientes():
    pedidos = db.pedidos.find({"comprobante.estado": "RECIBIDO", "estado_pago": {"$ne": "APROBADO"}})
    return [_fila_pedido(p) for p in pedidos.sort("fecha", -1).limit(200)]


@router_admin.post("/comprobantes/{pedido_id}/rechazar")
def rechazar_comprobante(pedido_id: str, datos: DecisionRevision, usuario: dict = Depends(verificar_admin)):
    motivo = _motivo(datos.motivo)
    pedido = _pedido(pedido_id)
    if not pedido.get("comprobante"):
        raise HTTPException(status_code=404, detail="El pedido no tiene comprobante.")
    db.pedidos.update_one({"_id": pedido["_id"]}, {"$set": {
        "comprobante.estado": "RECHAZADO", "comprobante.motivo": motivo}})
    auditoria_service.registrar(db, usuario, "pago", "rechazar_comprobante", pedido_id,
                                {"comprobante": "RECIBIDO"}, {"comprobante": "RECHAZADO"},
                                motivo=motivo, sensible=True)
    return {"ok": True}


# ==========================================
# ADMIN: CUENTAS CORRIENTES
# ==========================================

@router_admin.get("/cuentas-corrientes")
def cuentas_corrientes():
    filas = []
    filtro = {"$or": [{"cuenta_corriente_habilitada": True}, {"saldo_cta_cte": {"$gt": 0}},
                      {"estado_cliente": "MAYORISTA"}, {"tipo": "B2B"}]}
    for cliente in db.clientes.find(filtro):
        if cliente.get("rol") == "ADMIN":
            continue
        filas.append({
            "email": cliente.get("email", ""),
            "nombre": cliente.get("nombre", ""),
            "empresa": cliente.get("empresa", ""),
            "estado_cliente": cliente.get("estado_cliente") or "",
            **medios_pago_service.cuenta_corriente_de(cliente),
        })
    return sorted(filas, key=lambda f: (-f["saldo"], f["email"]))


class CuentaCorriente(BaseModel):
    model_config = ConfigDict(extra="forbid")
    habilitada: bool | None = None
    limite_credito: float | None = Field(default=None, ge=0, le=1e10)
    ajuste_saldo: float | None = Field(default=None, ge=-1e10, le=1e10)
    motivo: str = Field(min_length=1, max_length=500)


@router_admin.patch("/cuentas-corrientes/{email}")
def actualizar_cuenta_corriente(email: str, datos: CuentaCorriente, usuario: dict = Depends(verificar_admin)):
    motivo = _motivo(datos.motivo)
    cliente = db.clientes.find_one({"email": email.strip().lower()})
    if not cliente or cliente.get("rol") == "ADMIN":
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    antes = medios_pago_service.cuenta_corriente_de(cliente)
    cambios = {}
    if datos.habilitada is not None:
        cambios["cuenta_corriente_habilitada"] = datos.habilitada
    if datos.limite_credito is not None:
        cambios["limite_credito"] = round(datos.limite_credito, 2)
    if not cambios and not datos.ajuste_saldo:
        raise HTTPException(status_code=400, detail="No se envió ningún cambio.")
    if cambios:
        db.clientes.update_one({"_id": cliente["_id"]}, {"$set": cambios})
    if datos.ajuste_saldo:
        # Pagos de deuda (negativo) o cargos manuales (positivo). admin-hoy:
        # queda como movimiento en el estado de cuenta.
        from services import cuenta_corriente_service
        cambios["saldo_cta_cte"] = cuenta_corriente_service.registrar_ajuste(
            db, cliente.get("email"), datos.ajuste_saldo, motivo, por=usuario.get("email", ""))
    despues = medios_pago_service.cuenta_corriente_de(dict(cliente, **cambios))
    auditoria_service.registrar(db, usuario, "cuenta_corriente", "actualizar", cliente.get("email"),
                                antes, despues, motivo=motivo, sensible=True)
    return {"ok": True, "cuenta_corriente": despues}


# ==========================================
# ADMIN: CONTROL INTERNO
# ==========================================

@router_admin.get("/acciones-sensibles")
def acciones_sensibles(limite: int = Query(default=200, ge=1, le=500)):
    filas = []
    for fila in db.auditoria.find({"sensible": True}).sort("fecha", -1).limit(limite):
        filas.append(_serializar(dict(fila)))
    return filas


class AjusteImportes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total: float = Field(gt=0, le=1e10)
    motivo: str = Field(min_length=1, max_length=500)


@router_admin.patch("/pedidos/{pedido_id}/total")
def ajustar_total(pedido_id: str, datos: AjusteImportes, usuario: dict = Depends(verificar_admin)):
    """Única forma de cambiar el total de un pedido: con motivo y auditoría."""
    motivo = _motivo(datos.motivo)
    pedido = _pedido(pedido_id)
    if pedido.get("estado_pago") == "APROBADO":
        raise HTTPException(status_code=409, detail="No se puede cambiar el total de un pedido pagado.")
    if pedido.get("estado") in {"CANCELADO", "RECHAZADO"}:
        raise HTTPException(status_code=409, detail="El pedido está cancelado.")
    if pedido.get("cuenta_corriente_cargada"):
        raise HTTPException(status_code=409,
                            detail="El pedido está cargado a cuenta corriente: cancelalo y generá uno nuevo.")
    total_anterior = round(float(pedido.get("total") or 0), 2)
    nuevo_total = round(datos.total, 2)
    diferencia = round(nuevo_total - total_anterior, 2)
    actualizado = dict(pedido, total=nuevo_total)
    from decimal import Decimal
    from services.precio_service import desglosar_iva_incluido
    neto = Decimal(str(max(0.0, nuevo_total - float(pedido.get("costo_envio") or 0)))).quantize(Decimal("0.01"))
    neto_gravado, iva = desglosar_iva_incluido(neto)
    cambios = {
        "total": nuevo_total,
        "neto_gravado": float(neto_gravado),
        "iva": float(iva),
        "ajuste_manual": round(float(pedido.get("ajuste_manual") or 0) + diferencia, 2),
        "ajuste_motivo": motivo,
        "ajuste_por": usuario.get("email", ""),
        "ajuste_fecha": _ahora(),
    }
    sello = seguridad_service.sellar(actualizado)
    if sello:
        cambios["sello"] = sello
    sin_link = {"preference_id": "", "checkout_url": ""}
    db.pedidos.update_one({"_id": pedido["_id"], "estado_pago": {"$ne": "APROBADO"}},
                          {"$set": cambios, "$unset": sin_link})
    auditoria_service.registrar(db, usuario, "pedido", "ajustar_total", pedido_id,
                                {"total": total_anterior}, {"total": nuevo_total},
                                motivo=motivo, sensible=True)
    return {"ok": True, "total": nuevo_total}


@router_admin.get("/integridad")
def integridad(limite: int = Query(default=500, ge=1, le=2000)):
    """Pedidos con importes alterados por fuera del sistema o pagados sin registro."""
    alterados, pagados_sin_registro = [], []
    for pedido in db.pedidos.find({}).sort("fecha", -1).limit(limite):
        if seguridad_service.verificar_sello(pedido) == "ALTERADO":
            alterados.append(_fila_pedido(pedido))
        if pedido.get("estado_pago") == "APROBADO" and pedido.get("sello"):
            registrado = db.pagos.find_one({"pedido_id": str(pedido["_id"]), "estado": "APROBADO"})
            if not registrado:
                pagados_sin_registro.append(_fila_pedido(pedido))
    return {"alterados": alterados, "pagados_sin_registro": pagados_sin_registro,
            "sello_activo": bool(seguridad_service.sellar({"items": []}))}
