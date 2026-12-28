"""Migración Etapa 2 + 3 (idempotente, SIMULACIÓN por defecto).

Uso (desde la carpeta backend, con MONGO_URI y MONGO_DB_NAME en el entorno o en .env):

    python -m scripts.migracion_etapa2_3                 # simulación: solo informa
    python -m scripts.migracion_etapa2_3 --aplicar       # aplica índices + estados de clientes
    python -m scripts.migracion_etapa2_3 --aplicar --ofertas-iniciales
    python -m scripts.migracion_etapa2_3 --aplicar --ofertas-iniciales --crear-proveedores

Qué hace (todo se puede correr varias veces sin duplicar nada):
1. Crea índices para las colecciones nuevas (ofertas_proveedor, seriales,
   auditoria, gastos, descuentos, sincronizaciones) y productos.maestro_codigo.
2. Completa ``estado_cliente`` donde falte (ACTIVO / INACTIVO según ``activo``).
   No cambia ``activo`` ni ninguna otra cosa del cliente.
3. (opcional, --ofertas-iniciales) Crea una oferta de proveedor por cada producto
   que tenga el texto ``proveedor`` cargado y aún no tenga oferta de ese
   proveedor. Usa el SKU del producto y su ``precio_costo`` si existe.
   No toca precios ni productos.

Nunca imprime la cadena de conexión ni credenciales.
"""

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

INDICES = [
    ("ofertas_proveedor", [("producto_codigo", 1)], {}),
    ("ofertas_proveedor", [("proveedor_id", 1), ("sku_proveedor", 1)], {}),
    ("ofertas_proveedor", [("sync.diferencia_pendiente", 1)], {"sparse": True}),
    ("seriales", [("producto_codigo", 1), ("serial", 1)], {"unique": True}),
    ("seriales", [("serial", 1)], {}),
    ("seriales", [("pedido_id", 1)], {}),
    ("seriales", [("cliente_email", 1)], {}),
    ("auditoria", [("fecha", -1)], {}),
    ("auditoria", [("entidad", 1), ("fecha", -1)], {}),
    ("gastos", [("fecha", -1)], {}),
    ("descuentos", [("activo", 1), ("tipo", 1)], {}),
    ("sincronizaciones", [("inicio", -1)], {}),
    ("productos", [("maestro_codigo", 1)], {"sparse": True}),
]


def _nombre_indice(claves):
    return "_".join(f"{campo}_{orden}" for campo, orden in claves)


def crear_indices(database, aplicar: bool) -> list[str]:
    acciones = []
    for coleccion, claves, opciones in INDICES:
        nombre = _nombre_indice(claves)
        existentes = (
            set(database[coleccion].index_information().keys())
            if coleccion in database.list_collection_names() else set()
        )
        if nombre in existentes:
            continue
        acciones.append(f"índice {coleccion}.{nombre}")
        if aplicar:
            database[coleccion].create_index(claves, name=nombre, **opciones)
    return acciones


def completar_estados_clientes(database, aplicar: bool) -> dict:
    filtro_activos = {"estado_cliente": {"$exists": False}, "activo": {"$ne": False}}
    filtro_inactivos = {"estado_cliente": {"$exists": False}, "activo": False}
    resultado = {
        "a_ACTIVO": database.clientes.count_documents(filtro_activos),
        "a_INACTIVO": database.clientes.count_documents(filtro_inactivos),
    }
    if aplicar:
        database.clientes.update_many(filtro_activos, {"$set": {"estado_cliente": "ACTIVO"}})
        database.clientes.update_many(filtro_inactivos, {"$set": {"estado_cliente": "INACTIVO"}})
    return resultado


def ofertas_iniciales(database, aplicar: bool, crear_proveedores: bool) -> dict:
    proveedores = {}
    for proveedor in database.proveedores.find({}, {"empresa": 1, "conector": 1}):
        proveedores[str(proveedor.get("empresa", "")).strip().lower()] = proveedor
    creadas, ya_tenian, sin_proveedor, proveedores_nuevos = 0, 0, set(), []
    ahora = datetime.now(timezone.utc)
    for producto in database.productos.find(
        {"proveedor": {"$nin": [None, ""]}},
        {"codigo": 1, "sku": 1, "proveedor": 1, "precio_costo": 1},
    ):
        nombre = str(producto["proveedor"]).strip()
        proveedor = proveedores.get(nombre.lower())
        if proveedor is None:
            if not crear_proveedores:
                sin_proveedor.add(nombre)
                continue
            documento = {
                "empresa": nombre, "contacto": "", "email": "", "telefono": "", "cuit": "",
                "sitio_web": "", "direccion": "", "notas": "Creado por la migración Etapa 2",
                "conector": "impotools" if re.search(r"impotools", nombre, re.I) else "",
                "activo": True, "creado_en": ahora,
            }
            proveedores_nuevos.append(nombre)
            if aplicar:
                documento["_id"] = database.proveedores.insert_one(documento).inserted_id
            else:
                documento["_id"] = f"(nuevo:{nombre})"
            proveedores[nombre.lower()] = documento
            proveedor = documento
        proveedor_id = str(proveedor["_id"])
        if database.ofertas_proveedor.find_one({"producto_codigo": producto["codigo"], "proveedor_id": proveedor_id}):
            ya_tenian += 1
            continue
        creadas += 1
        if aplicar:
            costo = producto.get("precio_costo")
            database.ofertas_proveedor.insert_one({
                "producto_codigo": producto["codigo"],
                "proveedor_id": proveedor_id,
                "proveedor_nombre": proveedor.get("empresa", nombre),
                "conector": proveedor.get("conector", ""),
                "sku_proveedor": str(producto.get("sku") or producto["codigo"]),
                "costo": float(costo) if isinstance(costo, (int, float)) and costo > 0 else None,
                "precio": None, "stock": None, "disponibilidad": "DESCONOCIDO",
                "link": "", "nota": "Creada por la migración Etapa 2",
                "activo": True, "creado_en": ahora, "actualizado_en": ahora,
                "origen_actualizacion": "migracion",
            })
    return {
        "ofertas_a_crear": creadas,
        "productos_que_ya_tenian_oferta": ya_tenian,
        "proveedores_inexistentes": sorted(sin_proveedor),
        "proveedores_a_crear": proveedores_nuevos,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aplicar", action="store_true", help="Escribe en la base (sin esto, solo simula).")
    parser.add_argument("--ofertas-iniciales", action="store_true")
    parser.add_argument("--crear-proveedores", action="store_true")
    args = parser.parse_args(argv)

    from database.mongodb import db  # usa MONGO_URI / MONGO_DB_NAME

    modo = "APLICAR" if args.aplicar else "SIMULACIÓN (no se escribe nada)"
    print(f"Migración Etapa 2+3 — modo: {modo} — base: {db.name}")
    for accion in crear_indices(db, args.aplicar):
        print(("  creado " if args.aplicar else "  crearía ") + accion)
    print("  estados de clientes:", completar_estados_clientes(db, args.aplicar))
    if args.ofertas_iniciales:
        print("  ofertas iniciales:", ofertas_iniciales(db, args.aplicar, args.crear_proveedores))
    print("Listo." if args.aplicar else "Simulación terminada. Repetí con --aplicar para escribir.")


if __name__ == "__main__":
    main()
