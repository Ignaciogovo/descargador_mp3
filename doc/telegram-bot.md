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
    
    # Validar que sea una URL y extraer el video_id
    if es_url_valida(texto):
        video_id = extraer_video_id(texto)
        if video_id:
            url_cache[f"{user_id}|{video_id}"] = texto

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
async def handle_callback(update, context):
    """Se ejecuta cuando el usuario hace clic en un botón"""
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    if not es_usuario_autorizado(user_id):
        registrar_intento_bloqueado(user_id, query.data)
        await query.message.reply_text("⛔ No tienes permiso para usar este bot.")
        return

    formato, video_id = query.data.split("|", 1)
    chat_id = query.message.chat_id
    await query.edit_message_reply_markup(reply_markup=None)

    cache_key = f"{user_id}|{video_id}"
    url = url_cache.pop(cache_key, f"https://youtu.be/{video_id}")

    callback_estado = crear_callback_telegram(user_id, chat_id, context, formato)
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

El envío del archivo no se hace con un bucle de espera: `crear_callback_telegram()`
recibe los estados `en_cola`, `avance_cola`, `descargando` y `completado`, y al
terminar envía el audio/vídeo con `context.bot.send_audio()` o `send_video()`.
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

```python
import re

URL_PATTERN = re.compile(
    r'https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/playlist\?list=)'
    r'[\w\-]+(?:&[\w=&-]*)?|'
    r'https?://(?:www\.)?[\w\-]+\.[\w\-]+(?:/[\w\-./?=&#%]*)?',
    re.IGNORECASE
)

YOUTUBE_VIDEO_PATTERN = re.compile(r'(?:v=|/)([a-zA-Z0-9_-]{11})')

def es_url_valida(texto):
    return bool(URL_PATTERN.match(texto.strip()))

def extraer_video_id(url):
    match = YOUTUBE_VIDEO_PATTERN.search(url)
    return match.group(1) if match else None
```

El patrón acepta:
- `https://www.youtube.com/watch?v=xxxxx`
- `https://youtu.be/xxxxx`
- `https://youtube.com/playlist?list=xxxxx`

La segunda rama del regex es genérica para URLs con dominio; el flujo de
descarga está pensado para YouTube, así que conviene enviar solo URLs de YouTube.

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
