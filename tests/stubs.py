"""Stubs mínimos para ejecutar tests sin dependencias opcionales."""

import sys
import types


def instalar_stubs():
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        modulo = types.ModuleType("yt_dlp")
        modulo.YoutubeDL = None
        sys.modules["yt_dlp"] = modulo

    try:
        import dotenv  # noqa: F401
    except ImportError:
        modulo = types.ModuleType("dotenv")
        modulo.load_dotenv = lambda *a, **k: None
        sys.modules["dotenv"] = modulo

    try:
        import nest_asyncio  # noqa: F401
    except ImportError:
        modulo = types.ModuleType("nest_asyncio")
        modulo.apply = lambda: None
        sys.modules["nest_asyncio"] = modulo

    try:
        import telegram  # noqa: F401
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
        import telegram.ext as ext  # noqa: F401
    except ImportError:
        ext = types.ModuleType("telegram.ext")
        sys.modules["telegram.ext"] = ext
        telegram.ext = ext

    for nombre in (
        "Application",
        "CommandHandler",
        "MessageHandler",
        "CallbackQueryHandler",
    ):
        if not hasattr(ext, nombre):
            setattr(ext, nombre, type(nombre, (), {}))
    if not hasattr(ext, "ContextTypes"):
        class ContextTypes:
            DEFAULT_TYPE = object

        ext.ContextTypes = ContextTypes
    if not hasattr(ext, "filters"):
        class _Filters:
            TEXT = object()
            COMMAND = object()

        ext.filters = _Filters()
