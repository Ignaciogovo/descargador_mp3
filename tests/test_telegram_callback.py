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

try:
    import yt_dlp  # noqa: F401
except ImportError:
    sys.modules["yt_dlp"] = types.ModuleType("yt_dlp")
try:
    import imageio_ffmpeg  # noqa: F401
except ImportError:
    _m = types.ModuleType("imageio_ffmpeg")
    _m.get_ffmpeg_exe = lambda: "ffmpeg"
    sys.modules["imageio_ffmpeg"] = _m
try:
    import dotenv  # noqa: F401
except ImportError:
    _m = types.ModuleType("dotenv")
    _m.load_dotenv = lambda *a, **k: None
    sys.modules["dotenv"] = _m
try:
    import nest_asyncio  # noqa: F401
except ImportError:
    _m = types.ModuleType("nest_asyncio")
    _m.apply = lambda: None
    sys.modules["nest_asyncio"] = _m
try:
    import telegram
except ImportError:
    telegram = types.ModuleType("telegram")
    sys.modules["telegram"] = telegram

if not hasattr(telegram, "Update"):
    class Update:
        pass

    telegram.Update = Update
if not hasattr(telegram, "InlineKeyboardButton"):
    class InlineKeyboardButton:
        def __init__(self, *args, **kwargs):
            pass

    telegram.InlineKeyboardButton = InlineKeyboardButton
if not hasattr(telegram, "InlineKeyboardMarkup"):
    class InlineKeyboardMarkup:
        def __init__(self, *args, **kwargs):
            pass

    telegram.InlineKeyboardMarkup = InlineKeyboardMarkup

try:
    import telegram.ext as _ext
except ImportError:
    _ext = types.ModuleType("telegram.ext")
    sys.modules["telegram.ext"] = _ext
    telegram.ext = _ext

if not hasattr(_ext, "Application"):
    class Application:
        pass

    _ext.Application = Application
if not hasattr(_ext, "CommandHandler"):
    class CommandHandler:
        pass

    _ext.CommandHandler = CommandHandler
if not hasattr(_ext, "MessageHandler"):
    class MessageHandler:
        pass

    _ext.MessageHandler = MessageHandler
if not hasattr(_ext, "CallbackQueryHandler"):
    class CallbackQueryHandler:
        pass

    _ext.CallbackQueryHandler = CallbackQueryHandler
if not hasattr(_ext, "ContextTypes"):
    class ContextTypes:
        DEFAULT_TYPE = object

    _ext.ContextTypes = ContextTypes
if not hasattr(_ext, "filters"):
    class _Filters:
        TEXT = object()
        COMMAND = object()

    _ext.filters = _Filters()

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
        with mock.patch.object(telegram_bot, "_bot_loop", None), \
                mock.patch("builtins.print") as imprimir:
            callback("avance_cola", posicion=0)
        self.assertTrue(imprimir.called)
        self.assertIn("Sin loop activo", str(imprimir.call_args_list[0]))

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


if __name__ == "__main__":
    unittest.main()
