"""Pruebas de acceso: logger, usuarios y decorador de autorización."""

import asyncio
import logging
import os
import sys
import tempfile
import unittest
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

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


class _BaseAcceso(unittest.TestCase):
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

    def _flush_logs(self):
        for handler in logging.getLogger("access_control").handlers:
            handler.flush()


class TestUsuarios(_BaseAcceso):
    def test_anadir_listar_y_buscar(self):
        exito, mensaje = acceso.anadir_usuario("123456789", "Usuario Uno")
        self.assertTrue(exito, mensaje)
        self.assertIn("123456789", acceso.obtener_usuarios_autorizados())
        self.assertEqual(acceso.buscar_nombre_por_id("123456789"), "Usuario Uno")
        lista = acceso.listar_usuarios()
        self.assertIn("Usuario Uno", lista)
        self.assertIn("123456789", lista)

    def test_anadir_duplicado(self):
        acceso.anadir_usuario("123456789", "Usuario Uno")
        exito, mensaje = acceso.anadir_usuario("123456789", "Otro")
        self.assertFalse(exito)
        self.assertIn("ya está", mensaje.lower())

    def test_anadir_validaciones(self):
        casos = [
            ("abc", "Nombre"),
            ("123456", "Nombre"),
            ("1234567890123", "Nombre"),
            ("123456789", ""),
            ("123456789", "A"),
            ("123456789", "x" * 51),
            ("123456789", "Nombre|ConPipe"),
        ]
        for user_id, nombre in casos:
            with self.subTest(user_id=user_id, nombre=nombre):
                exito, _ = acceso.anadir_usuario(user_id, nombre)
                self.assertFalse(exito)

    def test_eliminar_conserva_comentarios_y_lineas(self):
        self._escribir_usuarios(
            "# comentario\n123456789|Usuario Uno\n987654321|Usuario Dos\n"
        )
        exito, mensaje = acceso.eliminar_usuario("123456789")
        self.assertTrue(exito, mensaje)
        with open(acceso.ARCHIVO_USUARIOS, encoding="utf-8") as f:
            contenido = f.read()
        self.assertIn("# comentario", contenido)
        self.assertIn("987654321|Usuario Dos", contenido)
        self.assertNotIn("123456789", contenido)

    def test_nombre_con_pipe_existente_se_lee_completo(self):
        self._escribir_usuarios("123456789|Nombre|ConPipe\n")
        self.assertEqual(acceso.buscar_nombre_por_id("123456789"), "Nombre|ConPipe")

    def test_fallo_al_reescribir_no_vacia_el_archivo(self):
        self._escribir_usuarios("123456789|Usuario Uno\n")
        with mock.patch.object(acceso.os, "replace", side_effect=OSError("fallo")):
            exito, _ = acceso.eliminar_usuario("123456789")
        self.assertFalse(exito)
        with open(acceso.ARCHIVO_USUARIOS, encoding="utf-8") as f:
            self.assertIn("123456789|Usuario Uno", f.read())

    def test_eliminar_usuario_y_validaciones(self):
        acceso.anadir_usuario("123456789", "Usuario Uno")
        exito, mensaje = acceso.eliminar_usuario("123456789")
        self.assertTrue(exito, mensaje)
        self.assertNotIn("123456789", acceso.obtener_usuarios_autorizados())

        exito, mensaje = acceso.eliminar_usuario("123456789")
        self.assertFalse(exito)
        self.assertIn("no está", mensaje.lower())

        for user_id in ("abc", "123456", "1234567890123"):
            with self.subTest(user_id=user_id):
                exito, _ = acceso.eliminar_usuario(user_id)
                self.assertFalse(exito)

    def test_listar_vacio(self):
        self.assertEqual(acceso.listar_usuarios(), "No hay usuarios autorizados")

    def test_es_admin_y_autorizacion(self):
        self.assertTrue(acceso.es_admin("123456789"))
        self.assertFalse(acceso.es_admin("987654321"))

        os.environ["CONTROL_ACCESO"] = "N"
        self.assertTrue(acceso.es_usuario_autorizado("999999999"))

        os.environ["CONTROL_ACCESO"] = "S"
        self.assertTrue(acceso.es_usuario_autorizado("123456789"))
        self.assertFalse(acceso.es_usuario_autorizado("999999999"))

        acceso.anadir_usuario("222222222", "Autorizado")
        self.assertTrue(acceso.es_usuario_autorizado("222222222"))

        with mock.patch.dict(os.environ, {"TELEGRAM_ADMIN_ID": ""}):
            self.assertFalse(acceso.es_admin("123456789"))


class TestDecorador(_BaseAcceso):
    def _update_mensaje(self, user_id, texto="hola"):
        return SimpleNamespace(
            effective_user=SimpleNamespace(id=user_id),
            effective_chat=SimpleNamespace(id=42),
            message=SimpleNamespace(text=texto, reply_text=mock.AsyncMock()),
            callback_query=None,
        )

    def _update_callback(self, user_id, data="mp3|dQw4w9WgXcQ"):
        query = SimpleNamespace(
            data=data,
            answer=mock.AsyncMock(),
            message=SimpleNamespace(reply_text=mock.AsyncMock(), chat_id=42),
        )
        return SimpleNamespace(
            effective_user=SimpleNamespace(id=user_id),
            effective_chat=SimpleNamespace(id=42),
            message=None,
            callback_query=query,
        )

    def _handler(self):
        llamadas = []

        @acceso.requiere_autorizacion
        async def handler(update, context):
            llamadas.append(True)
            return "ok"

        return handler, llamadas

    def test_mensaje_autorizado(self):
        os.environ["CONTROL_ACCESO"] = "S"
        self._escribir_usuarios("222222222|Autorizado\n")
        handler, llamadas = self._handler()
        update = self._update_mensaje(222222222)

        asyncio.run(handler(update, None))

        self.assertEqual(llamadas, [True])
        update.message.reply_text.assert_not_awaited()
        self._flush_logs()
        with open(acceso.ARCHIVO_LOG, encoding="utf-8") as f:
            self.assertIn("ACCESS=OK", f.read())

    def test_mensaje_no_autorizado(self):
        os.environ["CONTROL_ACCESO"] = "S"
        handler, llamadas = self._handler()
        update = self._update_mensaje(999999999, "hola")

        asyncio.run(handler(update, None))

        self.assertEqual(llamadas, [])
        update.message.reply_text.assert_awaited_once()
        self.assertIn(
            "No tienes permiso", update.message.reply_text.await_args.args[0]
        )
        self._flush_logs()
        with open(acceso.ARCHIVO_LOG, encoding="utf-8") as f:
            self.assertIn("user_id=999999999", f.read())

    def test_callback_no_autorizado_no_lanza_attributeerror(self):
        os.environ["CONTROL_ACCESO"] = "S"
        handler, llamadas = self._handler()
        update = self._update_callback(999999999)

        asyncio.run(handler(update, None))

        self.assertEqual(llamadas, [])
        update.callback_query.answer.assert_awaited_once()
        update.callback_query.message.reply_text.assert_awaited_once()

    def test_callback_autorizado(self):
        os.environ["CONTROL_ACCESO"] = "S"
        self._escribir_usuarios("222222222|Autorizado\n")
        handler, llamadas = self._handler()
        update = self._update_callback(222222222)

        asyncio.run(handler(update, None))

        self.assertEqual(llamadas, [True])
        update.callback_query.answer.assert_not_awaited()

    def test_control_acceso_desactivado_pasa_siempre(self):
        os.environ["CONTROL_ACCESO"] = "N"
        handler, llamadas = self._handler()
        update = self._update_mensaje(999999999)

        asyncio.run(handler(update, None))

        self.assertEqual(llamadas, [True])


if __name__ == "__main__":
    unittest.main()
