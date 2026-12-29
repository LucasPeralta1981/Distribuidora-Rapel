"""CORS: FRONTEND_PUBLIC_URL siempre se permite, además de CORS_ALLOWED_ORIGINS.

Se importa main en un proceso aparte para poder variar las variables de entorno.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]

BASE_ENV = {
    "MONGO_URI": "mongodb://127.0.0.1:27017/?connectTimeoutMS=100&serverSelectionTimeoutMS=100",
    "MONGO_DB_NAME": "rapel_test_unit",
    "JWT_SECRET": "backend-tests-only-jwt-secret",
    "MERCADOPAGO_ACCESS_TOKEN": "TEST-0000000000000000",
    "MERCADOPAGO_WEBHOOK_SECRET": "backend-tests-only-webhook-secret",
    "BACKEND_PUBLIC_URL": "https://backend.test.invalid",
}


def _origenes(**extra):
    env = {k: v for k, v in os.environ.items()
           if k not in ("FRONTEND_PUBLIC_URL", "CORS_ALLOWED_ORIGINS")}
    env.update(BASE_ENV)
    env.update(extra)
    salida = subprocess.run(
        [sys.executable, "-c", "import json, main; print(json.dumps(main.cors_origins))"],
        cwd=BACKEND_ROOT, env=env, capture_output=True, text=True, check=True,
    )
    return json.loads(salida.stdout.strip().splitlines()[-1])


class CorsTest(unittest.TestCase):
    def test_sin_lista_usa_frontend_y_locales(self):
        origenes = _origenes(FRONTEND_PUBLIC_URL="https://rapel-web.example.app/")
        self.assertEqual(origenes[0], "https://rapel-web.example.app")
        self.assertIn("http://localhost:3000", origenes)

    def test_lista_mas_frontend_sin_duplicar(self):
        origenes = _origenes(
            FRONTEND_PUBLIC_URL="https://rapel-web.example.app",
            CORS_ALLOWED_ORIGINS="https://distribuidora-rapel.netlify.app, https://rapel-web.example.app/",
        )
        self.assertEqual(
            origenes,
            ["https://rapel-web.example.app", "https://distribuidora-rapel.netlify.app"],
        )


if __name__ == "__main__":
    unittest.main()
