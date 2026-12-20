"""Pruebas del logger compartido."""

import logging
import os
import sys
import tempfile
import unittest
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from unittest import mock

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

import cola_logs  # noqa: E402
import logging_config  # noqa: E402


class TestLoggingConfig(unittest.TestCase):
    def test_cola_no_usa_rotacion_concurrente(self):
        nombre = "test_cola_logging"
        logger = logging.getLogger(nombre)
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"LOG_DIR": tmp}):
            logger = cola_logs.setup_logger(nombre)
            handlers = [h for h in logger.handlers if h.__class__.__name__ != "StreamHandler"]
            self.assertTrue(handlers)
            self.assertFalse(isinstance(handlers[0], TimedRotatingFileHandler))
            logger.info("prueba", extra={"colatype": "test"})
            for handler in logger.handlers:
                handler.flush()
            self.assertTrue((Path(tmp) / "cola_descargas.log").exists())

        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

    def test_helper_no_duplica_handlers(self):
        nombre = "test_logging_unico"
        logger = logging.getLogger(nombre)
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, "log.txt")
            logging_config.configurar_logger(nombre, ruta, "%(message)s")
            logging_config.configurar_logger(nombre, ruta, "%(message)s")
            self.assertEqual(len(logger.handlers), 1)
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()


if __name__ == "__main__":
    unittest.main()
