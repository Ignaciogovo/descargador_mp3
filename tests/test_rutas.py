"""Pruebas de rutas base (app/rutas.py): sin /app fijo y con LOG_DIR configurable."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

import acceso  # noqa: E402
import rutas  # noqa: E402


class TestRutas(unittest.TestCase):
    def test_base_dir_es_la_carpeta_app(self):
        self.assertEqual(rutas.BASE_DIR, APP_DIR.resolve())
        self.assertEqual(rutas.BASE_DIR.name, "app")
        self.assertNotEqual(str(rutas.BASE_DIR), "/app")

    def test_descargas_y_config_cuelgan_de_base(self):
        self.assertEqual(rutas.DOWNLOADS_DIR, rutas.BASE_DIR / "downloads")
        self.assertEqual(rutas.CONFIG_DIR, rutas.BASE_DIR / "config")

    def test_acceso_usa_rutas_de_la_base(self):
        self.assertEqual(acceso.CARPETA_CONFIG, str(rutas.BASE_DIR / "config"))
        self.assertNotEqual(acceso.CARPETA_LOGS, "/app/logs")
        self.assertEqual(
            acceso.ARCHIVO_USUARIOS,
            os.path.join(acceso.CARPETA_CONFIG, "usuarios_autorizados.txt"),
        )
        self.assertEqual(
            acceso.ARCHIVO_LOG,
            os.path.join(acceso.CARPETA_LOGS, "access.log"),
        )

    def _salida_en_subproceso(self, codigo, log_dir):
        env = os.environ.copy()
        if log_dir is None:
            env.pop("LOG_DIR", None)
        else:
            env["LOG_DIR"] = log_dir
        salida = subprocess.check_output(
            [sys.executable, "-c", codigo],
            cwd=str(APP_DIR),
            env=env,
            text=True,
        )
        return salida.strip()

    def _logs_dir_en_subproceso(self, log_dir):
        return self._salida_en_subproceso(
            "import rutas; print(rutas.LOGS_DIR)", log_dir
        )

    def test_acceso_por_defecto_en_subproceso(self):
        salida = self._salida_en_subproceso(
            "import acceso; print(acceso.CARPETA_LOGS); print(acceso.ARCHIVO_LOG)",
            None,
        ).splitlines()
        self.assertEqual(salida, [
            str(APP_DIR / "logs"),
            str(APP_DIR / "logs" / "access.log"),
        ])


    def test_log_dir_se_respeta(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self._logs_dir_en_subproceso(tmp), tmp)

    def test_log_dir_vacio_o_ausente_cae_a_base_logs(self):
        self.assertEqual(
            self._logs_dir_en_subproceso(None),
            str(APP_DIR / "logs"),
        )
        self.assertEqual(
            self._logs_dir_en_subproceso(""),
            str(APP_DIR / "logs"),
        )


if __name__ == "__main__":
    unittest.main()
