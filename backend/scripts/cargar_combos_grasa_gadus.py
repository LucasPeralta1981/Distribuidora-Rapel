"""Carga las 3 opciones de compra de la oferta "GRASA SHELL GADUS S2 V220 2 · BALDE 18 KG".

Usar DESPUÉS de publicar el backend con las opciones de compra. Pasa por la API
(PUT /ofertas/{id}/opciones) con un token de administrador, así se aplican las
mismas validaciones que en el panel. No toca la base directamente.

    export RAPEL_API=https://rapel-api-322219123365.southamerica-east1.run.app
    export RAPEL_TOKEN=<token de admin: localStorage "token" del panel>
    python scripts/cargar_combos_grasa_gadus.py            # muestra lo que va a cargar
    python scripts/cargar_combos_grasa_gadus.py --aplicar  # lo carga

También se puede cargar a mano en /admin/ofertas → la placa → "Opciones de compra".
"""

import json
import os
import sys

import requests

OFERTA_ID = os.getenv("RAPEL_OFERTA_ID", "6b327b956511b739bf09357c")
HASTA = "2026-12-31"
TITULO = "GRASA SHELL GADUS S2 V220 2 · BALDE 18 KG"

OPCIONES = [
    {
        "nombre": "Sólo la grasa",
        "items": [{"codigo": "L60337", "cantidad": 1}],  # Shell Gadus S2 V220 2 x 18 kg
        "precio": 349900,
        "hasta": HASTA,
    },
    {
        "nombre": "Combo 1: grasa + pistola de engrase",
        "items": [
            {"codigo": "L60337", "cantidad": 1},
            {"codigo": "EGGN4001", "cantidad": 1},  # Pistola De Engrase EMTOP
        ],
        "precio": 379900,
        "hasta": HASTA,
    },
    {
        "nombre": "Combo 2: grasa + balde de engrase 16 kg EMTOP",
        "items": [
            {"codigo": "L60337", "cantidad": 1},
            {"codigo": "EMHY1A16", "cantidad": 1},  # Balde De Engrase 16Kg 3000Psi Flexible 1,5Mts U3
        ],
        "precio": 519900,
        "hasta": HASTA,
    },
]


def main() -> int:
    api = os.getenv("RAPEL_API", "https://rapel-api-322219123365.southamerica-east1.run.app").rstrip("/")
    cuerpo = {"opciones": OPCIONES}
    print(f"Oferta {OFERTA_ID} en {api}")
    print(json.dumps(cuerpo, ensure_ascii=False, indent=2))
    if "--aplicar" not in sys.argv:
        print("\nVista previa. Agregá --aplicar para cargarlo.")
        return 0
    token = os.getenv("RAPEL_TOKEN")
    if not token:
        print("Falta RAPEL_TOKEN (token de administrador).")
        return 1
    respuesta = requests.put(
        f"{api}/ofertas/{OFERTA_ID}/opciones",
        json=cuerpo,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    print(respuesta.status_code, respuesta.text[:2000])
    if not respuesta.ok:
        return 1
    # La placa no tenía título: se usa en el mensaje de WhatsApp y en el carrito.
    titulo = requests.patch(
        f"{api}/ofertas/{OFERTA_ID}",
        json={"titulo": TITULO},
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    print("título:", titulo.status_code)
    return 0 if titulo.ok else 1


if __name__ == "__main__":
    sys.exit(main())
