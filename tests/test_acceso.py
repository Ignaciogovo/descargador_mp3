"""Pruebas de acceso: rutas y logger con fallback a /tmp."""

import logging
import os
import sys
import tempfile
import unittest
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

import acceso  # noqa: E402


class TestAccesoLogger(unittest.TestCase):
    def setUp(self):
        self._orig = {
            "CARPETA_LOGS": acceso.CARPETA_LOGS,
            "ARCHIVO_LOG": acceso.ARCHIVO_LOG,
        }
        self._logger_original = acceso._logger
        acceso._logger = None
        logger = logging.getLogger("access_control")
        self._handlers_originales = list(logger.handlers)
        for handler in self._handlers_originales:
            logger.removeHandler(handler)

    def tearDown(self):
        logger = logging.getLogger("access_control")
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        for handler in self._handlers_originales:
            logger.addHandler(handler)
        acceso._logger = self._logger_original
        for nombre, valor in self._orig.items():
            setattr(acceso, nombre, valor)

    def test_logger_escribe_en_carpeta_configurada(self):
        with tempfile.TemporaryDirectory() as tmp:
            acceso.CARPETA_LOGS = tmp
            acceso.ARCHIVO_LOG = os.path.join(tmp, "access.log")
            logger = acceso._obtener_logger()
            logger.warning("prueba")
            for handler in logger.handlers:
                handler.flush()
            self.assertTrue(os.path.exists(acceso.ARCHIVO_LOG))

    def test_logger_cae_a_tmp_si_no_puede_crear_carpeta(self):
        with tempfile.TemporaryDirectory() as tmp:
            bloqueo = os.path.join(tmp, "no_es_carpeta")
            with open(bloqueo, "w", encoding="utf-8") as f:
                f.write("x")
            carpeta_imposible = os.path.join(bloqueo, "logs")
            acceso.CARPETA_LOGS = carpeta_imposible
            acceso.ARCHIVO_LOG = os.path.join(carpeta_imposible, "access.log")

            logger = acceso._obtener_logger()
            logger.warning("prueba fallback")

            handlers = [
                h for h in logger.handlers if isinstance(h, TimedRotatingFileHandler)
            ]
            self.assertTrue(handlers)
            self.assertEqual(os.path.dirname(handlers[0].baseFilename), "/tmp")


if __name__ == "__main__":
    unittest.main()
