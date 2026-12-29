"""Cuenta corriente (admin-hoy): consulta del cliente y gestión del admin.

Cliente (sus propios datos, por token):   GET /cuenta-corriente/mia, /mia/pdf
Admin:  GET  /cuenta-corriente/admin/cuentas
        GET  /cuenta-corriente/admin/cliente/{email}            estado de cuenta
        GET  /cuenta-corriente/admin/cliente/{email}/pdf
        GET  /cuenta-corriente/admin/cliente/{email}/whatsapp   enlace wa.me con el resumen
        PUT  /cuenta-corriente/admin/cliente/{email}/configuracion  activar/pausar, límite, plazo
        POST /cuenta-corriente/admin/cliente/{email}/cobranza   pago total o parcial (más viejo primero)
        POST /cuenta-corriente/admin/cliente/{email}/ajuste     cargo o ajuste a favor, con motivo
"""

import os
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from database.mongodb import db
from services import auditoria_service, cuenta_corriente_service
from services.estado_cuenta_pdf import generar_estado_cuenta_pdf
from services.medios_pago_service import cuenta_corriente_de
from services.security_service import obtener_usuario_actual, verificar_admin

router = APIRouter(prefix="/cuenta-corriente", tags=["Cuenta corriente"])


def _cliente(email: str) -> dict:
    cliente = db.clientes.find_one({"email": str(email or "").strip().lower()})
    if not isinstance(cliente, dict) or cliente.get("rol") == "ADMIN":
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return cliente


def _pdf(datos: dict, email: str) -> Response:
    contenido = generar_estado_cuenta_pdf(datos)
    nombre = "estado-de-cuenta-" + "".join(c for c in email.split("@")[0] if c.isalnum())[:30] + ".pdf"
    return Response(content=contenido, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


def _tiene_cuenta(cliente: dict) -> bool:
    cuenta = cuenta_corriente_de(cliente)
    return bool(cuenta["marcada"] or cuenta["limite_credito"] > 0 or cuenta["saldo"] != 0)


# ------------------------------------------
# Cliente: su propia cuenta
# ------------------------------------------

@router.get("/mia")
def mi_cuenta(usuario: dict = Depends(obtener_usuario_actual)):
    cliente = db.clientes.find_one({"email": usuario.get("email")})
    if not isinstance(cliente, dict) or not _tiene_cuenta(cliente):
        return {"tiene_cuenta": False}
    datos = cuenta_corriente_service.estado_de_cuenta(db, cliente, para_cliente=True)
    datos["tiene_cuenta"] = True
    datos.pop("telefono", None)
    return datos


@router.get("/mia/pdf")
def mi_cuenta_pdf(usuario: dict = Depends(obtener_usuario_actual)):
    cliente = db.clientes.find_one({"email": usuario.get("email")})
    if not isinstance(cliente, dict) or not _tiene_cuenta(cliente):
        raise HTTPException(status_code=404, detail="No tenés cuenta corriente.")
    return _pdf(cuenta_corriente_service.estado_de_cuenta(db, cliente, para_cliente=True), cliente["email"])


# ------------------------------------------
# Admin
# ------------------------------------------

@router.get("/admin/cuentas", dependencies=[Depends(verificar_admin)])
def listar_cuentas():
    filas = []
    for cliente in db.clientes.find(cuenta_corriente_service.filtro_cuentas()):
        resumen = cuenta_corriente_service.resumen_cliente(db, cliente)
        resumen.pop("pedidos_pendientes", None)
        filas.append(resumen)
    filas.sort(key=lambda f: (-f["vencido"], -f["saldo"], f["email"]))
    return {
        "cuentas": filas,
        "totales": {
            "saldo": round(sum(max(0.0, f["saldo"]) for f in filas), 2),
            "vencido": round(sum(f["vencido"] for f in filas), 2),
            "por_vencer": round(sum(f["por_vencer"] for f in filas), 2),
            "habilitadas": sum(1 for f in filas if f["marcada"]),
        },
    }


@router.get("/admin/cliente/{email}", dependencies=[Depends(verificar_admin)])
def estado_cuenta_admin(email: str):
    return cuenta_corriente_service.estado_de_cuenta(db, _cliente(email))


@router.get("/admin/cliente/{email}/pdf", dependencies=[Depends(verificar_admin)])
def estado_cuenta_admin_pdf(email: str):
    cliente = _cliente(email)
    return _pdf(cuenta_corriente_service.estado_de_cuenta(db, cliente), cliente["email"])


@router.get("/admin/cliente/{email}/whatsapp", dependencies=[Depends(verificar_admin)])
def enlace_whatsapp(email: str):
    cliente = _cliente(email)
    resumen = cuenta_corriente_service.resumen_cliente(db, cliente)
    base = os.getenv("FRONTEND_PUBLIC_URL", "").strip().rstrip("/")
    texto = cuenta_corriente_service.mensaje_whatsapp(resumen, f"{base}/pedidos" if base else "")
    numero = numero_whatsapp(cliente.get("telefono", ""))
    url = f"https://wa.me/{numero}?text={quote(texto)}" if numero else f"https://wa.me/?text={quote(texto)}"
    return {"url": url, "texto": texto, "con_numero": bool(numero)}


def numero_whatsapp(telefono: str) -> str:
    """Igual que el panel (bandejaHoy.mjs): número argentino para wa.me."""
    d = "".join(c for c in str(telefono or "") if c.isdigit())
    if not d:
        return ""
    if d.startswith("00"):
        d = d[2:]
    if d.startswith("54"):
        d = d[2:]
        if d.startswith("9"):
            d = d[1:]
    if d.startswith("0"):
        d = d[1:]
    if len(d) == 12:
        for largo in (4, 3, 2):
            if d[largo:largo + 2] == "15":
                d = d[:largo] + d[largo + 2:]
                break
    if len(d) == 10:
        return "549" + d
    return d if 11 <= len(d) <= 15 else ""


class ConfiguracionCuenta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    habilitada: bool | None = None
    limite_credito: float | None = Field(default=None, ge=0, le=1e10)
    plazo_dias: int | None = Field(default=None, ge=0, le=365)
    motivo: str = Field(default="", max_length=500)


@router.put("/admin/cliente/{email}/configuracion")
def configurar_cuenta(email: str, datos: ConfiguracionCuenta, usuario: dict = Depends(verificar_admin)):
    cliente = _cliente(email)
    cambios = {}
    if datos.habilitada is not None:
        cambios["cuenta_corriente_habilitada"] = datos.habilitada
    if datos.limite_credito is not None:
        cambios["limite_credito"] = round(datos.limite_credito, 2)
    if datos.plazo_dias is not None:
        cambios["plazo_cta_cte_dias"] = int(datos.plazo_dias)
    if not cambios:
        raise HTTPException(status_code=400, detail="No se envió ningún cambio.")
    if cambios.get("cuenta_corriente_habilitada") and float(cambios.get("limite_credito", cliente.get("limite_credito") or 0)) <= 0:
        raise HTTPException(status_code=400, detail="Para activar la cuenta corriente poné un límite de crédito mayor a cero.")
    antes = {
        "habilitada": cliente.get("cuenta_corriente_habilitada") is True,
        "limite_credito": float(cliente.get("limite_credito") or 0),
        "plazo_dias": cuenta_corriente_service.plazo_de(cliente),
    }
    db.clientes.update_one({"_id": cliente["_id"]}, {"$set": cambios})
    despues = {
        "habilitada": cambios.get("cuenta_corriente_habilitada", antes["habilitada"]),
        "limite_credito": cambios.get("limite_credito", antes["limite_credito"]),
        "plazo_dias": cambios.get("plazo_cta_cte_dias", antes["plazo_dias"]),
    }
    auditoria_service.registrar(db, usuario, "cuenta_corriente", "configurar", cliente["email"], antes, despues,
                                motivo=datos.motivo.strip() or None, sensible=True)
    return {"ok": True, **cuenta_corriente_service.resumen_cliente(db, dict(cliente, **cambios))}


class Cobranza(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monto: float = Field(gt=0, le=1e10)
    medio_pago: str = Field(min_length=1, max_length=30)
    referencia: str = Field(default="", max_length=120)
    detalle: str = Field(default="", max_length=300)


@router.post("/admin/cliente/{email}/cobranza")
def cobrar(email: str, datos: Cobranza, usuario: dict = Depends(verificar_admin)):
    cliente = _cliente(email)
    try:
        resultado = cuenta_corriente_service.registrar_cobranza(
            db, cliente["email"], datos.monto, datos.medio_pago, referencia=datos.referencia.strip(),
            detalle=datos.detalle.strip(), por=(usuario or {}).get("email", ""),
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    auditoria_service.registrar(
        db, usuario, "cuenta_corriente", "cobranza", cliente["email"],
        {"saldo": float(cliente.get("saldo_cta_cte") or 0)}, {"saldo": resultado["saldo"], "monto": resultado["monto"],
                                                               "medio": datos.medio_pago.upper()},
        motivo=datos.referencia.strip() or None, sensible=True,
    )
    return {"ok": True, **resultado}


class Ajuste(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ajuste: float = Field(ge=-1e10, le=1e10)
    motivo: str = Field(min_length=5, max_length=500)


@router.post("/admin/cliente/{email}/ajuste")
def ajustar(email: str, datos: Ajuste, usuario: dict = Depends(verificar_admin)):
    cliente = _cliente(email)
    if not round(datos.ajuste, 2):
        raise HTTPException(status_code=400, detail="El ajuste no puede ser cero.")
    saldo = cuenta_corriente_service.registrar_ajuste(db, cliente["email"], datos.ajuste, datos.motivo.strip(),
                                                      por=(usuario or {}).get("email", ""))
    auditoria_service.registrar(db, usuario, "cuenta_corriente", "ajuste", cliente["email"],
                                {"saldo": float(cliente.get("saldo_cta_cte") or 0)}, {"saldo": saldo},
                                motivo=datos.motivo.strip(), sensible=True)
    return {"ok": True, "saldo": saldo}
