"""Pruebas versionadas de los comandos /admin."""

import asyncio
import logging
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

try:
    import telegram  # noqa: F401
except ImportError:
    _tg = types.ModuleType("telegram")

    class Update:
        pass

    _tg.Update = Update
    _ext = types.ModuleType("telegram.ext")

    class ContextTypes:
        DEFAULT_TYPE = object

    _ext.ContextTypes = ContextTypes
    _tg.ext = _ext
    sys.modules["telegram"] = _tg
    sys.modules["telegram.ext"] = _ext

import acceso  # noqa: E402
import admin  # noqa: E402


class _FakeMessage:
    def __init__(self):
        self.texts = []
        self.chat_id = 1
        self.text = ""

    async def reply_text(self, text, **kwargs):
        self.texts.append(text)


class _FakeUpdate:
    def __init__(self, user_id):
        self.effective_user = SimpleNamespace(id=user_id)
        self.effective_chat = SimpleNamespace(id=1)
        self.message = _FakeMessage()
        self.callback_query = None


class _FakeContext:
    def __init__(self, args):
        self.args = args


class TestAdmin(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = {
            nombre: getattr(acceso, nombre)
            for nombre in (
                "CARPETA_CONFIG",
                "CARPETA_LOGS",
                "ARCHIVO_USUARIOS",
                "ARCHIVO_LOG",
            )
        }
        self._logger_original = acceso._logger
        acceso._logger = None
        logger = logging.getLogger("access_control")
        self._handlers_originales = list(logger.handlers)
        for handler in self._handlers_originales:
            logger.removeHandler(handler)
        self.addCleanup(self._restaurar)

        acceso.CARPETA_CONFIG = self._tmp.name
        acceso.CARPETA_LOGS = self._tmp.name
        acceso.ARCHIVO_USUARIOS = os.path.join(
            self._tmp.name, "usuarios_autorizados.txt"
        )
        acceso.ARCHIVO_LOG = os.path.join(self._tmp.name, "access.log")
        acceso._obtener_usuarios_raw.cache_clear()

        self._env = mock.patch.dict(
            os.environ,
            {"CONTROL_ACCESO": "N", "TELEGRAM_ADMIN_ID": "123456789"},
        )
        self._env.start()
        self.addCleanup(self._env.stop)

    def _restaurar(self):
        logger = logging.getLogger("access_control")
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        for handler in self._handlers_originales:
            logger.addHandler(handler)
        acceso._logger = self._logger_original
        for nombre, valor in self._orig.items():
            setattr(acceso, nombre, valor)
        acceso._obtener_usuarios_raw.cache_clear()

    def _escribir_usuarios(self, texto):
        with open(acceso.ARCHIVO_USUARIOS, "w", encoding="utf-8") as f:
            f.write(texto)
        acceso.limpiar_cache_usuarios()

    def _run(self, user_id, args):
        update = _FakeUpdate(user_id)
        context = _FakeContext(args)
        asyncio.run(admin.admin_command(update, context))
        return update.message.texts

    def test_no_admin_rechazado(self):
        textos = self._run("111111111", ["list"])
        self.assertIn("No tienes permiso", textos[0])

    def test_add_valido(self):
        textos = self._run("123456789", ["add", "987654321", "Nuevo Usuario"])
        self.assertIn("añadido", textos[0])
        self.assertIn("987654321", acceso.obtener_usuarios_autorizados())
        self.assertEqual(
            acceso.buscar_nombre_por_id("987654321"), "Nuevo Usuario"
        )

    def test_add_id_invalido(self):
        textos = self._run("123456789", ["add", "abc", "Nombre"])
        self.assertIn("user_id", textos[0])
        self.assertEqual(acceso.obtener_usuarios_autorizados(), set())

    def test_add_nombre_corto(self):
        textos = self._run("123456789", ["add", "987654321", "A"])
        self.assertIn("corto", textos[0])
        self.assertNotIn("987654321", acceso.obtener_usuarios_autorizados())

    def test_add_duplicado(self):
        self._escribir_usuarios("987654321|Existente\n")
        textos = self._run("123456789", ["add", "987654321", "Otro"])
        self.assertIn("ya está", textos[0].lower())

    def test_remove_valido(self):
        self._escribir_usuarios("987654321|Existente\n")
        textos = self._run("123456789", ["remove", "987654321"])
        self.assertIn("eliminado", textos[0])
        self.assertNotIn("987654321", acceso.obtener_usuarios_autorizados())

    def test_remove_id_invalido(self):
        textos = self._run("123456789", ["remove", "abc"])
        self.assertIn("user_id", textos[0])

    def test_remove_no_existe(self):
        textos = self._run("123456789", ["remove", "999999999"])
        self.assertIn("no está", textos[0].lower())

    def test_list(self):
        self._escribir_usuarios(
            "111111111|Primero\n222222222|Segundo\n"
        )
        textos = self._run("123456789", ["list"])
        self.assertIn("Primero", textos[0])
        self.assertIn("Segundo", textos[0])
        self.assertIn("111111111", textos[0])


if __name__ == "__main__":
    unittest.main()
