"""Pruebas versionadas de los comandos /admin."""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from stubs import instalar_stubs

instalar_stubs()

import acceso  # noqa: E402
import admin  # noqa: E402
from test_acceso import _BaseAcceso  # noqa: E402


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


class TestAdmin(_BaseAcceso):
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
