"""Corre una sincronización desde la línea de comandos (para un cron, opcional).

    python -m scripts.sincronizar_proveedores --conector impotools

Sin IMPOTOOLS_USER / IMPOTOOLS_PASSWORD no hace nada. Respeta las mismas
reglas que el botón "Sincronizar ahora" (una corrida a la vez, demoras,
no cambia precios públicos salvo que esté activado en la configuración).
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--conector", default="impotools")
    args = parser.parse_args(argv)

    from database.mongodb import db
    from services.sincronizacion import crear_conector
    from services.sincronizacion.motor import ejecutar_corrida, iniciar_corrida

    conector = crear_conector(args.conector)
    if conector is None:
        print("Conector desconocido.")
        return 2
    if not conector.habilitado():
        print(conector.motivo_deshabilitado())
        return 0
    corrida = iniciar_corrida(db, conector.nombre, "cron")
    if corrida is None:
        print("Ya hay una sincronización en curso.")
        return 0
    resumen = ejecutar_corrida(db, corrida, conector)
    print({k: v for k, v in resumen.items() if k != "fin"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
