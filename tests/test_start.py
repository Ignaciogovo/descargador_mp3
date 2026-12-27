"""Pruebas de supervisión de procesos de start.py."""

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

try:
    import dotenv  # noqa: F401
except ImportError:
    _m = types.ModuleType("dotenv")
    _m.load_dotenv = lambda *a, **k: None
    sys.modules["dotenv"] = _m

import start  # noqa: E402


class _ProcesoFalso:
    def __init__(self, name, vivos, exitcode=1):
        self.name = name
        self._vivos = list(vivos)
        self.exitcode = exitcode
        self.terminado = False

    def is_alive(self):
        if self._vivos:
            return self._vivos.pop(0)
        return False

    def terminate(self):
        self.terminado = True

    def join(self, timeout=None):
        pass


class TestSupervisionProcesos(unittest.TestCase):
    def test_detecta_proceso_muerto_sin_esperar(self):
        vivo = _ProcesoFalso("flask", [True, True, True])
        muerto = _ProcesoFalso("telegram", [False])
        caido = start.esperar_procesos([vivo, muerto], intervalo=0.01)
        self.assertIs(caido, muerto)

    def test_detecta_muerte_posterior(self):
        vivo = _ProcesoFalso("flask", [True, True, True])
        muere_luego = _ProcesoFalso("telegram", [True, True, False])
        caido = start.esperar_procesos([vivo, muere_luego], intervalo=0.01)
        self.assertIs(caido, muere_luego)

    def test_lista_vacia_no_bloquea(self):
        self.assertIsNone(start.esperar_procesos([], intervalo=0.01))


class TestVersion(unittest.TestCase):
    def test_leer_version(self):
        self.assertEqual(
            start.leer_version(),
            (APP_DIR.parent / "VERSION").read_text(encoding="utf-8").strip(),
        )

    def test_leer_version_sin_archivo(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(start, "BASE_DIR", Path(tmp) / "app"):
            self.assertEqual(start.leer_version(), "desconocida")


if __name__ == "__main__":
    unittest.main()
