from datetime import datetime

from bson import ObjectId

from database.mongodb import db


# ==========================================
# OBTENER PROXIMO NUMERO FACTURA
# ==========================================

def obtener_numero_factura():

    contador = db.contadores.find_one_and_update(
        {
            "_id": "facturas"
        },

        {
            "$inc": {
                "ultimo_numero": 1
            }
        },

        upsert=True,

        return_document=True
    )

    if not contador:

        contador = db.contadores.find_one(
            {
                "_id": "facturas"
            }
        )

    return contador["ultimo_numero"]


# ==========================================
# CREAR FACTURA
# ==========================================

LEYENDA_NO_FISCAL = "Comprobante no válido como factura"


def crear_factura(
    pedido_id,
    exigir_pago=True
):

    pedido_id_str = str(
        pedido_id
    )

    # ----------------------------------
    # EVITAR FACTURAS DUPLICADAS
    # ----------------------------------

    existente = db.facturas.find_one(
        {
            "pedido_id": pedido_id_str
        }
    )

    if existente:

        return existente

    # ----------------------------------
    # OBTENER PEDIDO
    # ----------------------------------

    if isinstance(
        pedido_id,
        str
    ):

        pedido_id_mongo = ObjectId(
            pedido_id
        )

    else:

        pedido_id_mongo = pedido_id

    pedido = db.pedidos.find_one(
        {
            "_id":
            pedido_id_mongo
        }
    )

    if not pedido:

        return None

    if exigir_pago and pedido.get("estado_pago") != "APROBADO":
        return None

    if pedido.get("estado") == "CANCELADO":
        return None

    # ----------------------------------
    # NUMERO DE FACTURA
    # ----------------------------------

    numero = obtener_numero_factura()

    # ----------------------------------
    # CREAR FACTURA
    # ----------------------------------

    factura = {

        "numero":
        numero,

        "pedido_id":
        str(
            pedido["_id"]
        ),

        "cliente_email":
        pedido.get(
            "cliente_email",
            ""
        ),

        "fecha":
        datetime.now(),

        "subtotal":
        pedido.get(
            "subtotal",
            0
        ),

        "descuento":
        pedido.get(
            "descuento",
            0
        ),

        "iva":
        pedido.get(
            "iva",
            0
        ),

        "costo_envio": pedido.get("costo_envio", 0),

        "tipo_entrega": pedido.get("tipo_entrega", "RETIRO"),

        "total":
        pedido.get(
            "total",
            0
        ),

        "estado":
        "EMITIDA",

        # Hasta integrar ARCA (CAE) el comprobante es interno.
        "valida_fiscal": False,

        "leyenda": LEYENDA_NO_FISCAL
    }

    db.facturas.insert_one(
        factura
    )

    return factura


# ==========================================
# OBTENER FACTURA POR PEDIDO
# ==========================================

def obtener_factura_por_pedido(
    pedido_id
):

    return db.facturas.find_one(
        {
            "pedido_id":
            str(pedido_id)
        }
    )


# ==========================================
# LISTAR FACTURAS
# ==========================================

def listar_facturas():

    facturas = []

    for factura in db.facturas.find():

        factura["_id"] = str(
            factura["_id"]
        )

        facturas.append(
            factura
        )

    return facturas
