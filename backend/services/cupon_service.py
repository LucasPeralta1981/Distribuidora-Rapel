from datetime import datetime

from database.mongodb import db


# ==========================================
# OBTENER CUPON
# ==========================================

def obtener_cupon(
    codigo: str
):

    return db.cupones.find_one(
        {
            "codigo":
            codigo
        }
    )


# ==========================================
# VALIDAR CUPON
# ==========================================

def validar_cupon(
    codigo: str
):

    cupon = obtener_cupon(
        codigo
    )

    if not cupon:

        return None

    if not cupon["activo"]:

        return None

    ahora = datetime.now()

    if ahora < cupon["fecha_inicio"]:

        return None

    if ahora > cupon["fecha_fin"]:

        return None

    if (
        cupon["usos_maximos"] > 0
        and
        cupon["usos_actuales"] >= cupon["usos_maximos"]
    ):

        return None

    return cupon


# ==========================================
# CALCULAR DESCUENTO
# ==========================================

def calcular_descuento(
    subtotal: float,
    codigo_cupon: str
):

    cupon = validar_cupon(
        codigo_cupon
    )

    if not cupon:

        return 0

    if cupon["tipo"] == "PORCENTAJE":

        return (
            subtotal
            * cupon["valor"]
            / 100
        )

    if cupon["tipo"] == "MONTO":

        return cupon["valor"]

    return 0


# ==========================================
# REGISTRAR USO
# ==========================================

def registrar_uso_cupon(
    codigo_cupon: str
):

    db.cupones.update_one(

        {
            "codigo":
            codigo_cupon
        },

        {
            "$inc": {
                "usos_actuales": 1
            }
        }
    )