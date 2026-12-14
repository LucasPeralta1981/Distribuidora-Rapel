from bson import ObjectId


def serialize_doc(doc):

    if not doc:
        return None

    doc["_id"] = str(doc["_id"])

    return doc


def serialize_docs(docs):

    resultado = []

    for doc in docs:

        doc["_id"] = str(doc["_id"])

        resultado.append(doc)

    return resultado


def convertir_objectid(id_str):

    try:

        return ObjectId(id_str)

    except Exception:

        return None