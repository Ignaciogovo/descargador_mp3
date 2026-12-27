import asyncio
import os

from archivos import borrar_archivos

TELEGRAM_MAX_FILE_SIZE = 50 * 1024 * 1024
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
                if estado == "avance_cola" and posicion == 0:
                    mensaje = f"📍 Tu descarga ha avanzado. Nueva posición: {posicion + 1}"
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
