import asyncio
import os

import nest_asyncio
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

import telegram_callback
from acceso import requiere_autorizacion
from admin import admin_command
from cola_descargas import cola_descargas
from gestion_download import download_mp3
from rutas import BASE_DIR
from telegram_callback import crear_callback_telegram
from urls import es_url_youtube, extraer_video_id, es_video_id_valido

nest_asyncio.apply()

load_dotenv(BASE_DIR / '.env')
load_dotenv(BASE_DIR.parent / '.env')
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_MAX_FILE_SIZE = telegram_callback.TELEGRAM_MAX_FILE_SIZE

print(f"[TELEGRAM_BOT] Token encontrado: {'SI' if TOKEN else 'NO'}")


@requiere_autorizacion
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "¡Hola! 🎵\n\n"
        "Soy el bot de descarga de música/videos.\n"
        "Envíame una URL de YouTube y te preguntaré si quieres descargar MP3 o MP4."
    )


@requiere_autorizacion
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Comandos disponibles:\n"
        "/start - Iniciar el bot\n"
        "/help - Ver ayuda\n\n"
        "Solo envíame una URL de YouTube y selecciona el formato."
    )


def es_url_valida(texto: str) -> bool:
    url = texto.strip()
    return es_url_youtube(url) and extraer_video_id(url) is not None


@requiere_autorizacion
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = update.message.text.strip()

    if not es_url_valida(texto):
        await update.message.reply_text(
            "⚠️ La URL no parece válida. Por favor, envíame una URL de YouTube."
        )
        return

    video_id = extraer_video_id(texto)

    keyboard = [
        [
            InlineKeyboardButton("🎵 MP3", callback_data=f"mp3|{video_id}"),
            InlineKeyboardButton("🎬 MP4", callback_data=f"mp4|{video_id}"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        f"¿Qué formato deseas descargar?\n\n"
        f"URL: {texto}",
        reply_markup=reply_markup
    )


@requiere_autorizacion
async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    data = query.data
    chat_id = query.message.chat_id

    if "|" not in data:
        await context.bot.send_message(chat_id=chat_id, text="❌ Solicitud no válida.")
        return
    formato, video_id = data.split("|", 1)
    formato = formato.lower()
    if formato not in ("mp3", "mp4") or not es_video_id_valido(video_id):
        await context.bot.send_message(chat_id=chat_id, text="❌ Solicitud no válida.")
        return

    await query.edit_message_reply_markup(reply_markup=None)

    url = f"https://youtu.be/{video_id}"

    callback_estado = crear_callback_telegram(
        user_id, chat_id, context, formato, loop=telegram_callback._bot_loop
    )
    exito, posicion = cola_descargas.agregar(user_id, url, formato, estado_callback=callback_estado)
    
    if not exito:
        await context.bot.send_message(chat_id=chat_id, text=f"❌ {posicion}")
        return
    
    if posicion == 0:
        mensaje = "🔄 Tu descarga está siendo procesada..."
    else:
        mensaje = f"⏳ Tu descarga está en cola.\n📍 Posición: {posicion + 1}\nTe notificaré cuando avance o termine."
    
    await context.bot.send_message(chat_id=chat_id, text=mensaje)


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    print(f"Error en el bot: {context.error}")


async def main():
    if not TOKEN:
        print("[TELEGRAM_BOT] ERROR: TELEGRAM_BOT_TOKEN no configurado")
        raise RuntimeError("TELEGRAM_BOT_TOKEN no configurado")

    print("[TELEGRAM_BOT] Creando Application...")
    app = Application.builder().token(TOKEN).build()
    print("[TELEGRAM_BOT] Application creada")

    print("[TELEGRAM_BOT] Añadiendo handlers...")
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(error_handler)
    print("[TELEGRAM_BOT] Handlers añadidos")

    print("[TELEGRAM_BOT] Iniciando polling...")
    
    async with app:
        print("[TELEGRAM_BOT] Ejecutando run_polling...")
        await app.run_polling(drop_pending_updates=True)
        print("[TELEGRAM_BOT] Polling iniciado correctamente")


async def iniciar_bot():
    print("[TELEGRAM_BOT] Iniciando bot...")
    telegram_callback._bot_loop = asyncio.get_running_loop()

    print("[TELEGRAM_BOT] Ejecutando main()...")
    try:
        await main()
    except KeyboardInterrupt:
        print("[TELEGRAM_BOT] Interrumpido por usuario")
    except Exception as e:
        print(f"[TELEGRAM_BOT] Error general: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(iniciar_bot())
