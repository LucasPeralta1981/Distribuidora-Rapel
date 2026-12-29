"""Base de datos en memoria mínima (subconjunto de pymongo) para las pruebas de Etapa 2/3."""

import copy
import re
from types import SimpleNamespace

from bson import ObjectId


def _obtener(doc, ruta):
    actual = doc
    for parte in ruta.split("."):
        if isinstance(actual, dict) and parte in actual:
            actual = actual[parte]
        else:
            return _FALTA
    return actual


class _Falta:
    pass


_FALTA = _Falta()


def _compara(valor, condicion):
    if isinstance(condicion, dict) and any(str(k).startswith("$") for k in condicion):
        for op, arg in condicion.items():
            presente = valor is not _FALTA
            v = valor if presente else None
            if op == "$in":
                if isinstance(v, list):
                    if not any(x in arg for x in v):
                        return False
                elif v not in arg:
                    return False
            elif op == "$nin":
                if v in arg:
                    return False
            elif op == "$ne":
                if isinstance(v, list) and arg in v:
                    return False
                if v == arg:
                    return False
            elif op == "$exists":
                if presente != bool(arg):
                    return False
            elif op in ("$gt", "$gte", "$lt", "$lte"):
                if v is None:
                    return False
                try:
                    ok = {"$gt": v > arg, "$gte": v >= arg, "$lt": v < arg, "$lte": v <= arg}[op]
                except TypeError:
                    return False
                if not ok:
                    return False
            elif op == "$regex":
                flags = re.I if "i" in condicion.get("$options", "") else 0
                if not isinstance(v, str) or not re.search(arg, v, flags):
                    return False
            elif op == "$options":
                continue
            else:
                raise NotImplementedError(op)
        return True
    if valor is _FALTA:
        return condicion is None
    if isinstance(valor, list) and not isinstance(condicion, list):
        return condicion in valor
    return valor == condicion


def coincide(doc, filtro):
    for clave, condicion in (filtro or {}).items():
        if clave == "$or":
            if not any(coincide(doc, sub) for sub in condicion):
                return False
            continue
        if clave == "$and":
            if not all(coincide(doc, sub) for sub in condicion):
                return False
            continue
        if not _compara(_obtener(doc, clave), condicion):
            return False
    return True


def _poner(doc, ruta, valor):
    partes = ruta.split(".")
    for parte in partes[:-1]:
        doc = doc.setdefault(parte, {})
    doc[partes[-1]] = valor


def _proyectar(doc, proyeccion):
    """Proyección de inclusión simple ({"campo": 1, ...}); las de exclusión se ignoran."""
    campos = {k.split(".")[0] for k, v in (proyeccion or {}).items() if k != "_id"}
    if not campos or not all(v in (1, True) for k, v in proyeccion.items() if k != "_id"):
        return doc
    if proyeccion.get("_id", 1):
        campos.add("_id")
    return {k: v for k, v in doc.items() if k in campos}


class Cursor(list):
    def sort(self, clave, orden=1):
        # Acepta sort("campo", 1) o sort([("campo", 1), ("otro", -1)]) como pymongo.
        claves = clave if isinstance(clave, list) else [(clave, orden)]
        ordenado = list(self)
        for campo, sentido in reversed(claves):
            def k(d, campo=campo):
                v = _obtener(d, campo)
                if isinstance(v, ObjectId):
                    v = str(v)
                return (v is _FALTA or v is None, v if v is not _FALTA and v is not None else 0)
            try:
                ordenado = sorted(ordenado, key=k, reverse=sentido == -1)
            except TypeError:
                pass
        return Cursor(ordenado)

    def limit(self, n):
        return Cursor(self[:n]) if n else self

    def skip(self, n):
        return Cursor(self[n:])


class Coleccion:
    def __init__(self, docs=None):
        self.docs = [dict(d) for d in (docs or [])]
        for d in self.docs:
            d.setdefault("_id", ObjectId())

    def find(self, filtro=None, proyeccion=None):
        return Cursor(_proyectar(copy.deepcopy(d), proyeccion) for d in self.docs if coincide(d, filtro))

    def find_one(self, filtro=None, proyeccion=None):
        for d in self.docs:
            if coincide(d, filtro):
                return copy.deepcopy(d)
        return None

    def count_documents(self, filtro):
        return sum(1 for d in self.docs if coincide(d, filtro))

    def insert_one(self, doc):
        doc.setdefault("_id", ObjectId())
        self.docs.append(copy.deepcopy(doc))
        return SimpleNamespace(inserted_id=doc["_id"])

    def insert_many(self, docs):
        return SimpleNamespace(inserted_ids=[self.insert_one(d).inserted_id for d in docs])

    def _aplicar(self, doc, cambios):
        for op, campos in cambios.items():
            for campo, valor in campos.items():
                if op == "$set":
                    _poner(doc, campo, copy.deepcopy(valor))
                elif op == "$unset":
                    doc.pop(campo, None)
                elif op == "$addToSet":
                    lista = doc.setdefault(campo, [])
                    if valor not in lista:
                        lista.append(valor)
                elif op == "$push":
                    doc.setdefault(campo, []).append(copy.deepcopy(valor))
                elif op == "$inc":
                    _poner(doc, campo, (_obtener(doc, campo) if not isinstance(_obtener(doc, campo), _Falta) else 0) + valor)
                elif op == "$pull":
                    doc[campo] = [x for x in doc.get(campo, []) if x != valor]
                else:
                    raise NotImplementedError(op)

    def update_one(self, filtro, cambios, upsert=False):
        for d in self.docs:
            if coincide(d, filtro):
                self._aplicar(d, cambios)
                return SimpleNamespace(matched_count=1, modified_count=1)
        if upsert:
            nuevo = {k: v for k, v in filtro.items() if not k.startswith("$")}
            self._aplicar(nuevo, cambios)
            self.insert_one(nuevo)
        return SimpleNamespace(matched_count=0, modified_count=0)

    def find_one_and_update(self, filtro, cambios, upsert=False, return_document=False):
        for d in self.docs:
            if coincide(d, filtro):
                antes = copy.deepcopy(d)
                self._aplicar(d, cambios)
                return copy.deepcopy(d) if return_document else antes
        if upsert:
            nuevo = {k: v for k, v in filtro.items() if not k.startswith("$")}
            self._aplicar(nuevo, cambios)
            self.insert_one(nuevo)
            return copy.deepcopy(nuevo) if return_document else None
        return None

    def update_many(self, filtro, cambios):
        n = 0
        for d in self.docs:
            if coincide(d, filtro):
                self._aplicar(d, cambios)
                n += 1
        return SimpleNamespace(matched_count=n, modified_count=n)

    def delete_one(self, filtro):
        for i, d in enumerate(self.docs):
            if coincide(d, filtro):
                del self.docs[i]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    def delete_many(self, filtro):
        antes = len(self.docs)
        self.docs = [d for d in self.docs if not coincide(d, filtro)]
        return SimpleNamespace(deleted_count=antes - len(self.docs))

    def aggregate(self, pipeline):
        if pipeline and "$match" in pipeline[0]:
            return self._agregar(pipeline)
        grupo = pipeline[0]["$group"]
        clave = grupo["_id"].lstrip("$")
        salida = {}
        for d in self.docs:
            k = d.get(clave)
            fila = salida.setdefault(k, {"_id": k, "pedidos": 0, "ultimo": None})
            fila["pedidos"] += 1
            f = d.get("fecha")
            if f is not None and (fila["ultimo"] is None or f > fila["ultimo"]):
                fila["ultimo"] = f
        return list(salida.values())

    def _agregar(self, pipeline):
        """Subconjunto: $match, $group (con $sum), $sort y $limit."""
        filas = list(self.docs)  # solo lectura: $match/$group no modifican
        for etapa in pipeline:
            (operador, argumento), = etapa.items()
            if operador == "$match":
                filas = [d for d in filas if coincide(d, argumento)]
            elif operador == "$group":
                clave = argumento["_id"]
                salida = {}
                for d in filas:
                    k = d.get(clave.lstrip("$")) if isinstance(clave, str) else clave
                    fila = salida.setdefault(k, {"_id": k})
                    for nombre, acumulador in argumento.items():
                        if nombre == "_id":
                            continue
                        suma = acumulador["$sum"]
                        valor = suma if not isinstance(suma, str) else (d.get(suma.lstrip("$")) or 0)
                        fila[nombre] = fila.get(nombre, 0) + valor
                filas = list(salida.values())
            elif operador == "$sort":
                filas = Cursor(filas).sort(list(argumento.items()))
            elif operador == "$limit":
                filas = filas[:argumento]
            else:
                raise NotImplementedError(operador)
        return list(filas)

    def index_information(self):
        return {"_id_": {}, **getattr(self, "_indices", {})}

    def create_index(self, claves, name=None, **opciones):
        self._indices = getattr(self, "_indices", {})
        self._indices[name] = {"key": claves, **opciones}
        return name

    def distinct(self, campo):
        return sorted({d.get(campo) for d in self.docs if d.get(campo) is not None})


class BaseMemoria(SimpleNamespace):
    name = "memoria"

    def __getitem__(self, nombre):
        return getattr(self, nombre)

    def list_collection_names(self):
        return [k for k, v in vars(self).items() if isinstance(v, Coleccion)]

    def __getattr__(self, nombre):
        if nombre.startswith("__"):
            raise AttributeError(nombre)
        coleccion = Coleccion()
        setattr(self, nombre, coleccion)
        return coleccion
