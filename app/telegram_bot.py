import os
import asyncio
from typing import Optional
import nest_asyncio
nest_asyncio.apply()

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
from gestion_download import download_mp3, borrar_archivos
from cola_descargas import cola_descargas
from acceso import requiere_autorizacion, es_usuario_autorizado, registrar_intento_bloqueado, es_admin, buscar_nombre_por_id
from admin import admin_command
from dotenv import load_dotenv
from urls import es_url_youtube, extraer_video_id, es_video_id_valido

from rutas import BASE_DIR

load_dotenv(BASE_DIR / '.env')
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_MAX_FILE_SIZE = 50 * 1024 * 1024

print(f"[TELEGRAM_BOT] Token encontrado: {'SI' if TOKEN else 'NO'}")

def normalizar_url(url: str) -> str:
    video_id = extraer_video_id(url)
    if video_id:
        return f"https://youtu.be/{video_id}"
    return url

_bot_loop = None


def crear_callback_telegram(user_id, chat_id, context, formato=None, loop=None):
    """Crea un callback no bloqueante para los estados de la descarga."""
    def callback_telegram_sync(estado, **kwargs):
        loop_objetivo = loop or _bot_loop
        if loop_objetivo is None or loop_objetivo.is_closed():
            print(
                f"[TELEGRAM] Sin loop activo para callback {estado} "
                f"(user_id={user_id}, chat_id={chat_id})"
            )
            return

        posicion = kwargs.get('posicion', 0)
        archivo = kwargs.get('archivo', '')

        async def enviar_mensaje_async():
            try:
                if estado == "en_cola":
                    mensaje = (
                        f"⏳ Tu descarga está en cola.\n"
                        f"📍 Posición: {posicion + 1}\n"
                        f"Te notificaré cuando cambie la posición y cuando termine."
                    )
                    await context.bot.send_message(chat_id=chat_id, text=mensaje)

                elif estado == "avance_cola":
                    mensaje = f"📍 Tu descarga ha avanzado. Nueva posición: {posicion + 1}"
                    await context.bot.send_message(chat_id=chat_id, text=mensaje)

                elif estado == "descargando":
                    mensaje = "🔄 Tu descarga está siendo procesada..."
                    await context.bot.send_message(chat_id=chat_id, text=mensaje)

                elif estado == "completado":
                    if archivo and not archivo.startswith("Error:"):
                        try:
                            file_size = os.path.getsize(archivo)
                        except OSError:
                            file_size = 0

                        if file_size > TELEGRAM_MAX_FILE_SIZE:
                            await context.bot.send_message(
                                chat_id=chat_id,
                                text=(
                                    f"✅ Descarga completada pero no se puede enviar por Telegram.\n"
                                    f"📁 El archivo ({file_size / (1024*1024):.1f} MB) excede el límite de 50 MB que ofrece Telegram.\n"
                                    f"🌐 Podrías intentar descargar desde la web oficial de Descargador MP3 si tienes acceso a ella."
                                )
                            )
                            borrar_archivos(archivo)
                        else:
                            with open(archivo, "rb") as f:
                                if formato and formato.lower() == "mp3":
                                    await context.bot.send_audio(chat_id=chat_id, audio=f)
                                else:
                                    await context.bot.send_video(chat_id=chat_id, video=f)
                            await context.bot.send_message(
                                chat_id=chat_id,
                                text=f"✅ ¡Descarga completada! 🎵\nFormato: {formato.upper() if formato else 'MP3'}"
                            )
                    else:
                        await context.bot.send_message(
                            chat_id=chat_id,
                            text=f"❌ Error en la descarga:\n{archivo or 'Error desconocido'}"
                        )
            except Exception as e:
                print(f"[TELEGRAM] Error en callback {estado} (user_id={user_id}): {e}")
                try:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text="❌ No se pudo completar el envío por Telegram."
                    )
                except Exception as e_aviso:
                    print(f"[TELEGRAM] Error avisando fallo al usuario {user_id}: {e_aviso}")
                raise

        def _on_done(future):
            try:
                exc = future.exception()
            except Exception as e:
                exc = e
            if exc is not None:
                print(
                    f"[TELEGRAM] Error en callback {estado} "
                    f"(user_id={user_id}, chat_id={chat_id}): {exc}"
                )

        try:
            future = asyncio.run_coroutine_threadsafe(
                enviar_mensaje_async(), loop_objetivo
            )
            future.add_done_callback(_on_done)
        except Exception as e:
            print(f"[TELEGRAM] Error programando callback {estado}: {e}")

    return callback_telegram_sync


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
    user_id = update.effective_user.id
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


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from acceso import es_usuario_autorizado, registrar_intento_bloqueado, registrar_acceso_permitido
    
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    
    if not es_usuario_autorizado(user_id):
        registrar_intento_bloqueado(user_id, query.data)
        await query.message.reply_text(
            "⛔ No tienes permiso para usar este bot.\n"
            "Contacta con el administrador si crees que esto es un error."
        )
        return
    
    registrar_acceso_permitido(user_id, query.data)
    
    user_id_str = str(query.from_user.id)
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
        user_id, chat_id, context, formato, loop=_bot_loop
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
    global _bot_loop
    print("[TELEGRAM_BOT] Iniciando bot...")
    _bot_loop = asyncio.get_running_loop()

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
