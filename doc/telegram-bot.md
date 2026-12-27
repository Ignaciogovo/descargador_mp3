# Bot de Telegram

Este documento explica cómo funciona el bot de Telegram del proyecto.

---

## ¿Qué es un Bot de Telegram?

Un bot es un programa que interactúa con los usuarios dentro de Telegram. A diferencia de un chat normal, el bot está automatizado y puede:
- Responder a comandos (`/start`, `/help`)
- Mostrar botones interactivos
- Enviar archivos (audio, video, documentos)

---

## Cómo funciona el Bot

### Flujo de conversación

```
┌─────────────┐      ┌─────────────┐      ┌─────────────┐
│  Usuario    │ ───▶ │    Bot      │ ───▶ │   Usuario   │
│  envía URL  │      │  valida URL │      │  recibe     │
└─────────────┘      └─────────────┘      └─────────────┘
                                                 │
                                                 ▼
                                         ┌─────────────┐
                                         │    Bot      │
                                         │  muestra    │
                                         │  botones    │
                                         │ [MP3][MP4]  │
                                         └─────────────┘
                                                 │
                                                 ▼
┌─────────────┐      ┌─────────────┐      ┌─────────────┐
│  Usuario    │ ───▶ │    Bot      │ ───▶ │    Bot      │
│  elige MP3  │      │  agrega a   │      │  responde  │
│             │      │  cola       │      │  posición  │
└─────────────┘      └─────────────┘      └─────────────┘
                                                 │
                                                 ▼
                                         ┌─────────────┐
                                         │    Bot      │
                                         │ espera aviso│
                                         │  (callback) │
                                         └─────────────┘
                                                 │
                                                 ▼
                                         ┌─────────────┐
                                         │    Bot      │
                                         │  envía      │
                                         │  archivo    │
                                         └─────────────┘
```

---

## Comandos del Bot

| Comando | Descripción |
|---------|-------------|
| `/start` | Inicia el bot y muestra mensaje de bienvenida |
| `/help` | Muestra la ayuda con instrucciones |
| `/admin add <id> <nombre>` | Añade un usuario autorizado (solo administrador) |
| `/admin remove <id>` | Elimina un usuario autorizado (solo administrador) |
| `/admin list` | Lista los usuarios autorizados (solo administrador) |
| `/admin help` | Muestra la ayuda de administración |

Los handlers de comandos, mensajes y `/admin` pasan por el decorador
`@requiere_autorizacion` cuando `CONTROL_ACCESO=S`.

---

## Código del Bot

### Inicialización

```python
# Cargar token del bot
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")

# Crear aplicación
app = Application.builder().token(TOKEN).build()

# Añadir handlers (manejadores de eventos)
app.add_handler(CommandHandler("start", start_command))
app.add_handler(CommandHandler("help", help_command))
app.add_handler(CommandHandler("admin", admin_command))
app.add_handler(CallbackQueryHandler(handle_callback))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

# Iniciar polling de actualizaciones de Telegram
await app.run_polling(drop_pending_updates=True)
```

### Handler de mensajes

```python
async def handle_message(update, context):
    """Se ejecuta cuando el usuario envía un mensaje"""
    
    # Obtener el texto
    texto = update.message.text
    
    # Validar que sea una URL de YouTube y extraer el video_id
    if es_url_valida(texto):
        video_id = extraer_video_id(texto)

        # Mostrar botones para elegir formato
        keyboard = [
            [
                InlineKeyboardButton("🎵 MP3", callback_data=f"mp3|{video_id}"),
                InlineKeyboardButton("🎬 MP4", callback_data=f"mp4|{video_id}"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            "¿Qué formato deseas descargar?",
            reply_markup=reply_markup
        )
    else:
        # No es una URL válida
        await update.message.reply_text(
            "⚠️ La URL no parece válida. "
            "Por favor, envíame una URL de YouTube."
        )
```

### Handler de callbacks (botones)

```python
@requiere_autorizacion
async def handle_callback(update, context):
    """Se ejecuta cuando el usuario hace clic en un botón"""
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
        user_id, chat_id, context, formato, loop=_bot_loop
    )
    exito, posicion = cola_descargas.agregar(
        user_id, url, formato, estado_callback=callback_estado
    )
    if not exito:
        await context.bot.send_message(chat_id=chat_id, text=f"❌ {posicion}")
        return

    mensaje = (
        "🔄 Tu descarga está siendo procesada..."
        if posicion == 0
        else f"⏳ Tu descarga está en cola.\n📍 Posición: {posicion + 1}"
    )
    await context.bot.send_message(chat_id=chat_id, text=mensaje)
```

La autorización la aplica `@requiere_autorizacion`, que también funciona con
`CallbackQuery`. El envío del archivo no bloquea al worker: `crear_callback_telegram()`
programa la coroutine en el loop del bot con `asyncio.run_coroutine_threadsafe()`
y retorna inmediatamente. Recibe los estados `avance_cola` y `completado`; de
`avance_cola` solo avisa a la descarga que va a empezar. Al terminar envía el
audio/vídeo con `context.bot.send_audio()` o `send_video()`.
Si el fichero supera 50 MB, avisa al usuario y lo borra con `borrar_archivos()`.

---

## Diferencias entre Web y Telegram

| Aspecto | Interfaz Web | Bot de Telegram |
|---------|--------------|-----------------|
| **Interfaz** | Página HTML | Chat de Telegram |
| **Estado** | sessionStorage + polling | Callback de estado de la cola |
| **Frecuencia de consulta** | Cada 3-5 segundos | Sin polling de descarga; notificaciones por callback |
| **Envío de archivo** | Botón para descargar | Envío directo (límite 50 MB) |
| **Identificación** | session_id (`web_<uuid>`) | user_id de Telegram |

---

## Código de validación de URL

La validación es compartida entre web y Telegram en `app/urls.py`
(`es_url_valida` está en `app/telegram_bot.py`):

```python
def es_url_youtube(url):
    """True si es http(s) y el host pertenece a YouTube."""

def extraer_video_id(url):
    """Devuelve el id de 11 caracteres o None si no es válido."""

def es_video_id_valido(video_id):
    """True si el id tiene formato de id de YouTube."""

def es_url_valida(texto):
    url = texto.strip()
    return es_url_youtube(url) and extraer_video_id(url) is not None
```

Acepta `youtube.com/watch?v=...`, `youtu.be/...`, `/shorts/...`, `/embed/...`
y `/live/...`, y rechaza otros dominios y playlists sin vídeo.

---

## Errores comunes

### El bot no responde

**Causas posibles:**
1. Token incorrecto o no configurado
2. El bot no está iniciado
3. Error en el código

**Solución:** Revisar los logs del contenedor

### No envía el archivo

**Causas posibles:**
1. El archivo no existe
2. El archivo es muy grande (límite de Telegram: 50MB)
3. Error al abrir el archivo

**Solución:** Verificar que `downloads/` tiene el archivo

### Mensaje de "URL no válida"

**Causas posibles:**
1. La URL no es de YouTube
2. La URL tiene caracteres extraños

**Solución:** Verificar que la URL es de YouTube

---

## Configuración del Bot

Para usar el bot de Telegram, necesitas:

1. **Crear un bot** con @BotFather en Telegram
2. **Obtener el token** (una cadena larga de caracteres)
3. **Configurar la variable de entorno** `TELEGRAM_BOT_TOKEN`
4. Opcional: `CONTROL_ACCESO=S` para activar la lista de autorizados y
   `TELEGRAM_ADMIN_ID` para el administrador que usa `/admin`.
   La lista se guarda en `app/config/usuarios_autorizados.txt` (`id|nombre`).

### Cómo obtener el token

1. Abre Telegram y busca @BotFather
2. Envía el comando `/newbot`
3. Sigue las instrucciones
4. Copia el token que te da (algo como `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`)

---

## Siguiente paso

Para ver cómo configurar el proyecto, lee [Configuración](configuracion.md).
