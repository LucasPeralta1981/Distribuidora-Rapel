"""Índices para el catálogo paginado. Idempotente y en SIMULACIÓN por defecto.

Uso (desde la carpeta backend, con MONGO_URI y MONGO_DB_NAME en el entorno o en .env):

    python -m scripts.migracion_paginacion             # simulación: solo informa
    python -m scripts.migracion_paginacion --aplicar   # crea los índices

Qué hace:
- Crea índices en ``productos`` para los filtros y órdenes de GET
  /productos/listado y /productos/admin/listado (rubro, marca, tipo,
  proveedor, destacados, precio, nombre, código y SKU).
- Crea en ``pedidos`` (estado, fecha) y (estado_pago, estado) para la bandeja
  "Hoy" del panel, y en ``clientes`` (solicitud_mayorista.estado).
- NO cambia datos ni borra índices. Si ya hay un índice con las mismas claves
  (aunque tenga otro nombre) no hace nada con él.

La aplicación funciona igual sin correrla: los índices sólo hacen más rápidos
los listados cuando el catálogo crece (~25.000 artículos).
La búsqueda por texto usa expresiones regulares (sin acentos ni mayúsculas),
que recorren los artículos del filtro; con este volumen responde bien.
Nunca imprime la cadena de conexión ni credenciales.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

INDICES = [
    ("productos", [("codigo", 1)], {}),
    ("productos", [("sku", 1)], {}),
    ("productos", [("activo", 1), ("categoria", 1), ("marca", 1)], {}),
    ("productos", [("activo", 1), ("categoria", 1), ("tipo", 1)], {}),
    ("productos", [("activo", 1), ("proveedor", 1)], {}),
    ("productos", [("activo", 1), ("destacado", -1), ("_id", 1)], {}),
    ("productos", [("activo", 1), ("precio", 1), ("codigo", 1)], {}),
    ("productos", [("activo", 1), ("nombre", 1), ("codigo", 1)], {}),
    # admin-hoy: bandeja "Hoy" del Resumen (GET /admin/hoy) y lista de
    # mayoristas por aprobar. Sólo índices: no toca pedidos ni clientes.
    ("pedidos", [("estado", 1), ("fecha", 1)], {}),
    ("pedidos", [("estado_pago", 1), ("estado", 1)], {}),
    ("clientes", [("solicitud_mayorista.estado", 1)], {"sparse": True}),
    # Cuenta corriente: movimientos por cliente y pedidos a cuenta abiertos.
    ("cta_cte_movimientos", [("cliente_email", 1), ("fecha", 1)], {}),
    ("pedidos", [("medio_pago", 1), ("cuenta_corriente_cargada", 1)], {}),
    # Gastos de la empresa: por mes/fecha y categoría; el único parcial evita
    # copias duplicadas de un gasto fijo en el mismo mes.
    ("gastos_empresa", [("mes", 1), ("fecha", -1)], {}),
    ("gastos_empresa", [("categoria", 1), ("fecha", -1)], {}),
    ("gastos_empresa", [("origen_fijo_id", 1), ("mes", 1)],
     {"unique": True, "partialFilterExpression": {"origen_fijo_id": {"$type": "string"}}}),
]


def _nombre_indice(claves):
    return "_".join(f"{campo}_{orden}" for campo, orden in claves)


def _claves_existentes(informacion: dict) -> set:
    claves = set()
    for datos in informacion.values():
        key = datos.get("key") if isinstance(datos, dict) else None
        if key:
            claves.add(tuple((str(c), int(o)) if isinstance(o, (int, float)) else (str(c), str(o)) for c, o in key))
    return claves


def crear_indices(database, aplicar: bool) -> list[str]:
    acciones = []
    for coleccion, claves, opciones in INDICES:
        nombre = _nombre_indice(claves)
        informacion = (
            database[coleccion].index_information()
            if coleccion in database.list_collection_names() else {}
        )
        if nombre in informacion or tuple(claves) in _claves_existentes(informacion):
            continue
        if aplicar:
            database[coleccion].create_index(claves, name=nombre, **opciones)
        acciones.append(f"{coleccion}.{nombre}")
    return acciones


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aplicar", action="store_true", help="Escribe en la base (sin esto, solo simula).")
    args = parser.parse_args(argv)

    from database.mongodb import db  # usa MONGO_URI / MONGO_DB_NAME

    modo = "APLICAR" if args.aplicar else "SIMULACIÓN (no se escribe nada)"
    print(f"Migración catálogo paginado — modo: {modo} — base: {db.name}")
    acciones = crear_indices(db, args.aplicar)
    for accion in acciones:
        print(("  creado " if args.aplicar else "  crearía ") + accion)
    if not acciones:
        print("  nada para hacer: los índices ya existen")


if __name__ == "__main__":
    main()
