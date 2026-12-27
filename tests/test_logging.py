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
    def test_cola_rota_y_usa_un_archivo_por_proceso(self):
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
            self.assertTrue(isinstance(handlers[0], TimedRotatingFileHandler))
            self.assertEqual(handlers[0].backupCount, 7)

            logger.info("prueba", extra={"colatype": "test"})
            for handler in logger.handlers:
                handler.flush()
            self.assertEqual(
                sorted(p.name for p in Path(tmp).glob("cola_descargas_*.log")),
                ["cola_descargas_mainprocess.log"],
            )

            handlers[0].doRollover()
            logger.info("tras rotar", extra={"colatype": "test"})
            for handler in logger.handlers:
                handler.flush()
            self.assertEqual(len(list(Path(tmp).glob("cola_descargas_mainprocess.log.*"))), 1)
            self.assertIn(
                "tras rotar",
                (Path(tmp) / "cola_descargas_mainprocess.log").read_text(encoding="utf-8"),
            )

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
