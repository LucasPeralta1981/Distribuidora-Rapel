"""Migración Etapa 4 (pagos y seguridad). Idempotente y en SIMULACIÓN por defecto.

Uso (desde la carpeta backend, con MONGO_URI y MONGO_DB_NAME en el entorno o en .env):

    python -m scripts.migracion_etapa4             # simulación: solo informa
    python -m scripts.migracion_etapa4 --aplicar   # crea los índices

Qué hace:
- Crea índices para las colecciones/campos nuevos (comprobantes,
  email_verificaciones, pedidos.revision.estado, pedidos.comprobante.estado,
  auditoria.sensible, pagos por cliente/estado).
- NO cambia datos: no toca pedidos, clientes, saldos ni precios. Los clientes
  existentes NO quedan marcados como "email sin verificar" (solo las cuentas
  nuevas), y los pedidos viejos quedan "sin sello" (no se marcan alterados).

La aplicación funciona igual sin correrla (los índices solo mejoran velocidad y
hacen que los enlaces de verificación venzan solos).
Nunca imprime la cadena de conexión ni credenciales.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

INDICES = [
    ("comprobantes", [("pedido_id", 1)], {}),
    ("email_verificaciones", [("token_hash", 1)], {}),
    ("email_verificaciones", [("email", 1), ("creado", -1)], {}),
    # Borra solos los enlaces de verificación vencidos.
    ("email_verificaciones", [("expira", 1)], {"expireAfterSeconds": 0}),
    ("pedidos", [("revision.estado", 1)], {"sparse": True}),
    ("pedidos", [("comprobante.estado", 1)], {"sparse": True}),
    ("pedidos", [("cliente_email", 1), ("fecha", -1)], {}),
    ("pagos", [("cliente_email", 1), ("estado", 1)], {}),
    ("auditoria", [("sensible", 1), ("fecha", -1)], {"sparse": True}),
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
    print(f"Migración Etapa 4 — modo: {modo} — base: {db.name}")
    acciones = crear_indices(db, args.aplicar)
    for accion in acciones:
        print(("  creado " if args.aplicar else "  crearía ") + accion)
    if not acciones:
        print("  nada para hacer: los índices ya existen")


if __name__ == "__main__":
    main()
