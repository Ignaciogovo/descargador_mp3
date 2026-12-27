"""Pruebas del callback de Telegram no bloqueante (sin red)."""

import asyncio
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("LOG_DIR", tempfile.mkdtemp(prefix="tg_logs_"))
APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from stubs import instalar_stubs

instalar_stubs()

import telegram_bot  # noqa: E402


class _BotFalso:
    def __init__(self, retardo=0.25, error=None):
        self.retardo = retardo
        self.error = error
        self.terminado = threading.Event()

    async def send_message(self, chat_id=None, text=None):
        if self.error:
            raise self.error
        await asyncio.sleep(self.retardo)
        self.terminado.set()

    async def send_audio(self, chat_id=None, audio=None):
        if self.error:
            raise self.error
        await asyncio.sleep(self.retardo)
        self.terminado.set()

    async def send_video(self, chat_id=None, video=None):
        if self.error:
            raise self.error
        await asyncio.sleep(self.retardo)
        self.terminado.set()


def _esperar(condicion, timeout=2.0):
    limite = time.time() + timeout
    while time.time() < limite:
        if condicion():
            return True
        time.sleep(0.01)
    return condicion()


class TestCallbackTelegram(unittest.TestCase):
    def setUp(self):
        self.loop = asyncio.new_event_loop()
        self.hilo = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.hilo.start()

    def tearDown(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.hilo.join(timeout=2)
        if not self.loop.is_closed():
            self.loop.close()

    def test_callback_no_bloquea_al_worker(self):
        bot = _BotFalso(retardo=0.25)
        context = SimpleNamespace(bot=bot)
        callback = telegram_bot.crear_callback_telegram(
            123, 456, context, "mp3", loop=self.loop
        )

        inicio = time.monotonic()
        callback("completado", archivo="Error: fallo simulado")
        duracion = time.monotonic() - inicio

        self.assertLess(duracion, 0.2)
        self.assertTrue(bot.terminado.wait(timeout=2))

    def test_error_en_coroutine_se_registra_sin_propagar(self):
        bot = _BotFalso(error=RuntimeError("fallo de envío"))
        context = SimpleNamespace(bot=bot)
        callback = telegram_bot.crear_callback_telegram(
            123, 456, context, "mp3", loop=self.loop
        )
        with mock.patch("builtins.print") as imprimir:
            callback("completado", archivo="Error: fallo simulado")
            self.assertTrue(_esperar(lambda: imprimir.called))
        self.assertTrue(
            any("Error" in str(call) for call in imprimir.call_args_list)
        )

    def test_sin_loop_no_revienta_y_registra(self):
        context = SimpleNamespace(bot=_BotFalso())
        callback = telegram_bot.crear_callback_telegram(
            123, 456, context, "mp3", loop=None
        )
        import telegram_callback

        with mock.patch.object(telegram_callback, "_bot_loop", None), \
                mock.patch("builtins.print") as imprimir:
            callback("avance_cola", posicion=0)
        self.assertTrue(imprimir.called)
        self.assertIn("Sin loop activo", str(imprimir.call_args_list[0]))

    def test_avance_cola_solo_avisa_al_siguiente(self):
        class _BotRegistro:
            def __init__(self):
                self.mensajes = []

            async def send_message(self, chat_id=None, text=None):
                self.mensajes.append(text)

        bot = _BotRegistro()
        callback = telegram_bot.crear_callback_telegram(
            123, 456, SimpleNamespace(bot=bot), "mp3", loop=self.loop
        )

        callback("avance_cola", posicion=2)
        time.sleep(0.2)
        self.assertEqual(bot.mensajes, [])

        callback("avance_cola", posicion=0)
        self.assertTrue(_esperar(lambda: len(bot.mensajes) == 1))

    def test_no_quedan_caches_en_memoria(self):
        self.assertFalse(hasattr(telegram_bot, "url_cache"))
        self.assertFalse(hasattr(telegram_bot, "user_sessions"))

    def test_dos_peticiones_mismo_video_usan_url_canonica(self):
        class FakeQuery:
            data = "mp3|dQw4w9WgXcQ"
            from_user = SimpleNamespace(id=123)
            message = SimpleNamespace(chat_id=456, reply_text=mock.AsyncMock())

            async def answer(self):
                pass

            async def edit_message_reply_markup(self, **kwargs):
                pass

        bot = _BotFalso(retardo=0)
        context = SimpleNamespace(bot=bot)
        update = SimpleNamespace(
            callback_query=FakeQuery(),
            effective_user=SimpleNamespace(id=123),
            effective_chat=SimpleNamespace(id=456),
            message=None,
        )
        capturadas = []

        def agregar(user_id, url, formato, estado_callback=None):
            capturadas.append(url)
            return True, 0

        with mock.patch.dict(os.environ, {"CONTROL_ACCESO": "N"}), \
                mock.patch.object(
                    telegram_bot.cola_descargas, "agregar", side_effect=agregar
                ):
            asyncio.run(telegram_bot.handle_callback(update, context))
            asyncio.run(telegram_bot.handle_callback(update, context))

        self.assertEqual(
            capturadas,
            ["https://youtu.be/dQw4w9WgXcQ", "https://youtu.be/dQw4w9WgXcQ"],
        )

    def test_callback_datos_invalidos_no_encola(self):
        for data in ("sinpipe", "mp3|bad", "exe|dQw4w9WgXcQ"):
            with self.subTest(data=data):
                class FakeQuery:
                    def __init__(self, data):
                        self.data = data
                        self.from_user = SimpleNamespace(id=123)
                        self.message = SimpleNamespace(
                            chat_id=456, reply_text=mock.AsyncMock()
                        )

                    async def answer(self):
                        pass

                    async def edit_message_reply_markup(self, **kwargs):
                        pass

                bot = _BotFalso(retardo=0)
                context = SimpleNamespace(bot=bot)
                update = SimpleNamespace(
                    callback_query=FakeQuery(data),
                    effective_user=SimpleNamespace(id=123),
                    effective_chat=SimpleNamespace(id=456),
                    message=None,
                )
                with mock.patch.dict(os.environ, {"CONTROL_ACCESO": "N"}), \
                        mock.patch.object(telegram_bot.cola_descargas, "agregar") as agregar:
                    asyncio.run(telegram_bot.handle_callback(update, context))
                agregar.assert_not_called()
                self.assertTrue(bot.terminado.is_set())

    def test_handle_message_rechaza_url_no_youtube(self):
        update = SimpleNamespace(
            effective_user=SimpleNamespace(id=123),
            effective_chat=SimpleNamespace(id=456),
            message=SimpleNamespace(
                text="https://example.com/algo", reply_text=mock.AsyncMock()
            ),
            callback_query=None,
        )
        with mock.patch.dict(os.environ, {"CONTROL_ACCESO": "N"}):
            asyncio.run(telegram_bot.handle_message(update, None))
        update.message.reply_text.assert_awaited_once()
        self.assertIn("no parece válida", update.message.reply_text.await_args.args[0])

    def test_handle_message_muestra_botones_con_video_id(self):
        update = SimpleNamespace(
            effective_user=SimpleNamespace(id=123),
            effective_chat=SimpleNamespace(id=456),
            message=SimpleNamespace(
                text="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                reply_text=mock.AsyncMock(),
            ),
            callback_query=None,
        )
        with mock.patch.dict(os.environ, {"CONTROL_ACCESO": "N"}):
            asyncio.run(telegram_bot.handle_message(update, None))
        update.message.reply_text.assert_awaited_once()
        texto = update.message.reply_text.await_args.args[0]
        self.assertIn("URL:", texto)
        self.assertIsNotNone(
            update.message.reply_text.await_args.kwargs.get("reply_markup")
        )


if __name__ == "__main__":
    unittest.main()
