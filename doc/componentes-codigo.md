# Componentes del Código

Este documento explica cada archivo del proyecto, qué hace y cómo funciona.

---

## 1. start.py - El Director de Orquesta

**Ubicación:** `app/start.py`

### ¿Qué hace?

Es el punto de entrada. Coordina qué servicios se inician y cómo.

### Código Principal

```python
# Configuración
MODO = os.environ.get('MODO', 'ambos').lower()

# Posibles valores:
# - "web"     → solo servidor web
# - "telegram"→ solo bot de Telegram
# - "ambos"   → ambos servicios (el más común)

# Hilo de limpieza (se ejecuta en segundo plano)
hilo_limpieza = threading.Thread(target=limpieza_periodica, daemon=True)
hilo_limpieza.start()

# Iniciar servicios según el modo
if MODO in ('web', 'ambos'):
    p_flask = multiprocessing.Process(target=proceso_flask, name='flask')
    p_flask.start()

if MODO in ('telegram', 'ambos'):
    p_telegram = multiprocessing.Process(target=proceso_telegram, name='telegram')
    p_telegram.start()
```

### Funciones principales

| Función | Qué hace |
|---------|----------|
| `limpieza_periodica()` | Cada 10 minutos (600 s), llama a `borrar_archivos()` |
| `proceso_flask()` | Inicia el servidor Flask en un proceso separado |
| `proceso_telegram()` | Inicia el bot de Telegram en un proceso separado |
| `multiprocessing.set_start_method('spawn')` | Fuerza el método `spawn` al arrancar |

### ¿Por qué usa multiprocessing?

Flask y Telegram Bot necesitan ejecutarse al mismo tiempo. Como Python tiene el **GIL** (Global Interpreter Lock), no podemos ejecutar dos "cosas de Python" al mismo tiempo con threads. Por eso usamos **procesos separados**.

---

## 2. app.py - Servidor Web (Flask)

**Ubicación:** `app/app.py`

### ¿Qué hace?

Maneja las peticiones HTTP de la interfaz web y la API.

### Endpoints (rutas)

```python
@app.route('/')                           # Página principal
def formulario():
    # GET: Muestra el formulario
    # POST: valida URL de YouTube y formato (mp3/mp4), inicia descarga
    #       Devuelve 400 si el formato o la URL no son válidos

@app.route('/estado_descarga')            # API: consultar estado
def estado_descarga():
    # Recibe: session_id
    # Devuelve: {estado, posicion, archivo}
    # Estado 'desconocido' si el session_id no existe

@app.route('/descargar')                  # API: descargar archivo
def descargar():
    # Recibe: archivo
    # Valida que la ruta esté dentro de downloads/ con ruta_descarga_segura()
    # Devuelve: el archivo para descargar o 404
```

### Validación y seguridad

- `es_url_youtube()` acepta solo dominios de YouTube (`youtube.com`, `youtu.be`, `youtube-nocookie.com`).
- `FORMATOS_PERMITIDOS = ('mp3', 'mp4')`.
- `ruta_descarga_segura()` impide servir rutas externas a `downloads/` (por ejemplo, `.env`).
- El `session_id` se genera con `web_` + `uuid.uuid4().hex`.

### Diccionario de estados

```python
estados_descarga = {
    "web_0fac961c2cf14365ba21073afeb401e8": {
        "estado": "completado",  # en_cola | completado | error (descargando/en_cola se derivan de la cola)
        "posicion": 0,
        "archivo": "downloads/cancion.mp3",
        "creado": 1700000000.0
    }
}
```

### Callback de estado

```python
def estado_callback_web(estado, session_id, **kwargs):
    """Solo guarda el resultado final; la posición se consulta a la cola."""
    if estado != "completado" or session_id not in estados_descarga:
        return
    archivo = kwargs.get('archivo', '')
    if archivo and not archivo.startswith("Error:"):
        estados_descarga[session_id] = {
            'estado': 'completado', 'posicion': 0,
            'archivo': archivo, 'creado': time.time()
        }
    else:
        estados_descarga[session_id] = {
            'estado': 'error', 'posicion': 0,
            'archivo': archivo or 'Error desconocido', 'creado': time.time()
        }
        else:
            estados_descarga[session_id] = {
                'estado': 'error', 'posicion': 0,
                'archivo': archivo or 'Error desconocido'
            }
```

---

## 3. cola_descargas.py - Sistema de Cola

**Ubicación:** `app/cola_descargas.py`

### ¿Qué hace?

Gestiona las descargas de forma ordenada, como una fila de cine.

### Clases

#### SolicitudDescarga

Representa una solicitud de descarga:

```python
class SolicitudDescarga:
    def __init__(self, user_id, url, formato, callback=None):
        self.user_id = "web_0fac961c2cf14365ba21073afeb401e8"
        self.url = "https://youtu.be/..."
        self.formato = "mp3"
        self.callback = callback
        self.resultado = None
        self.evento_listo = threading.Event()
        self.estado_callback = None
        self.posicion = None
```

#### ColaDescargas

La cola propiamente dicha:

```python
class ColaDescargas:
    def __init__(self):
        self.cola = queue.Queue()       # La cola de espera
        self.solicitudes = {}            # Dict de solicitudes activas
        self.lock = threading.Lock()    # Para evitar problemas de concurrencia
        self.worker_activo = False      # ¿Hay un worker funcionando?
        self.procesando = False          # ¿El worker está descargando algo?
```

El límite de solicitudes activas se lee de `MAX_COLA_DESCARGAS` (por defecto 50).
La posición de una solicitud es el número de solicitudes que tiene delante
(en espera + la que se está procesando).

### Métodos principales

| Método | Qué hace |
|--------|----------|
| `agregar(user_id, url, formato, callback=None, estado_callback=None)` | Añade una descarga a la cola y devuelve `(exito, posicion)` |
| `obtener_posicion(user_id)` | Dice en qué posición está, o `-1` si no existe |
| `_worker()` | El hilo que procesa las descargas de una en una |

### Cómo funciona el worker

```python
def _worker(self):
    while True:
        with self.lock:
            if self.cola.empty():
                self.worker_activo = False
                self.procesando = False
                return
            solicitud = self.cola.get()
            solicitud.posicion = 0
            self.procesando = True

        try:
            archivo = download_mp3(solicitud.url, solicitud.formato)
        except Exception as e:
            archivo = f"Error: {e}"

        if solicitud.estado_callback:
            solicitud.estado_callback("completado", archivo=archivo)

        # Al terminar, avisa a las que esperan y actualiza posiciones
        with self.lock:
            self.procesando = False
            self.solicitudes.pop(solicitud.user_id, None)
            en_espera = list(self.cola.queue)
            for sol in en_espera:
                sol.posicion = max(0, sol.posicion - 1)

        for sol in en_espera:
            if sol.estado_callback:
                sol.estado_callback("avance_cola", posicion=sol.posicion)
```

### El lock ( threading.Lock )

El lock es como un semáforo de un solo uso. Evita que dos hilos modifiquen algo al mismo tiempo:

```python
# Sin lock (problemático)
self.solicitudes[user_id] = solicitud
# ← En este momento, otro hilo podría modificar solicitudes

# Con lock (seguro)
with self.lock:  # "Yo uso esto, nadie más puede"
    self.solicitudes[user_id] = solicitud
# ← Ahora otros hilos pueden usar solicitudes
```

---

## 4. gestion_download.py - Descargador

**Ubicación:** `app/gestion_download.py`

### ¿Qué hace?

Descarga el video de YouTube y lo convierte al formato deseado.

### Función principal: download_mp3()

```python
def download_mp3(url, formato='mp3'):
    # Reintenta si YouTube devuelve HTTP 403 al descargar un medio
    intentos = (None, ['visionos'], ['tv_samsung'])
    error_msg = ""

    for player_client in intentos:
        try:
            yt_opts = {
                'verbose': True,
                'noplaylist': True,
                'outtmpl': str(DOWNLOADS_DIR / f'%(title)s_%(id)s_{token}.%(ext)s'),
                'extractor_retries': 3,
                'fragment_retries': 3,
            }
            if player_client:
                yt_opts['extractor_args'] = {
                    'youtube': {'player_client': player_client}
                }

            if formato.lower() == "mp3":
                yt_opts.update({
                    'format': 'bestaudio/best',
                    'writethumbnail': True,
                    'embed_thumbnail': True,
                    'postprocessors': [
                        {
                            'key': 'FFmpegExtractAudio',
                            'preferredcodec': 'mp3',
                            'preferredquality': '192',
                        },
                        {'key': 'EmbedThumbnail'},
                    ],
                })
            elif formato.lower() == "mp4":
                yt_opts.update({
                    'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best',
                    'merge_output_format': 'mp4',
                })

            ydl = yt_dlp.YoutubeDL(yt_opts)
            info = ydl.extract_info(url, download=True)
            return renombrar_archivo(ydl.prepare_filename(info))
        except Exception as e:
            error_msg = str(e)
            if "HTTP Error 403" not in error_msg:
                break

    return f"Error: No se pudo obtener la información del video. Detalles: {error_msg}"
```

### Opciones según formato

| Formato | Configuración de yt-dlp |
|---------|-------------------------|
| MP3 | `format: bestaudio/best` + `FFmpegExtractAudio` + `EmbedThumbnail` |
| MP4 | `bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best` + `merge_output_format: mp4` |

### Reintento ante HTTP 403

YouTube puede devolver un 403 intermitente al descargar el audio del cliente
`visionos`. Si ocurre:

1. Primer intento: configuración por defecto de yt-dlp.
2. Segundo intento: `extractor_args: {'youtube': {'player_client': ['visionos']}}`.
3. Tercer intento: `extractor_args: {'youtube': {'player_client': ['tv_samsung']}}`.

Solo se reintenta cuando el error indica HTTP 403 (por estado o por texto).
Otros errores salen inmediatamente. Los tests de esta lógica están en
`tests/test_gestion_download.py`.

La limpieza (`borrar_archivos`) y el renombrado (`renombrar_archivo`) viven en
`app/archivos.py`; la limpieza ignora `.part` y temporales.

---

## 5. telegram_bot.py - Bot de Telegram

**Ubicación:** `app/telegram_bot.py`

### ¿Qué hace?

Un bot de Telegram que responde a comandos y mensajes.

### Comandos

| Comando | Qué hace |
|---------|----------|
| `/start` | Mensaje de bienvenida |
| `/help` | Muestra ayuda |
| `/admin add <id> <nombre>` | Añade un usuario autorizado (solo administrador) |
| `/admin remove <id>` | Elimina un usuario autorizado (solo administrador) |
| `/admin list` | Lista usuarios autorizados (solo administrador) |
| `/admin help` | Muestra la ayuda de administración |

### Control de acceso

- `CONTROL_ACCESO=S/N` (por defecto `N`, todos pueden usar el bot).
- `TELEGRAM_ADMIN_ID` identifica al administrador; siempre es necesario para `/admin`.
- La lista de autorizados se guarda en `app/config/usuarios_autorizados.txt`
  con formato `id|nombre`.
- Los accesos permitidos y los intentos bloqueados se registran en
  `/app/logs/access.log`.

### Flujo de conversación

```
Usuario envía URL
       ↓
Bot valida URL y extrae el video_id
       ↓
Bot muestra botones [MP3] [MP4] (callback_data: formato|video_id)
       ↓
Usuario hace clic
       ↓
Bot comprueba autorización y agrega a cola con estado_callback
       ↓
La cola notifica avance_cola / completado
       ↓
El callback programa el envío en el loop del bot (no bloquea al worker)
       ↓
Al terminar, envía el archivo o el error
```

### Handlers

```python
@requiere_autorizacion
async def handle_message(update, context):
    """Valida la URL de YouTube y muestra botones de formato"""
    # Valida con urls.es_url_youtube() y extrae video_id con extraer_video_id()

@requiere_autorizacion
async def handle_callback(update, context):
    """Se ejecuta cuando el usuario hace clic en un botón"""
    # El decorador comprueba autorización
    # Valida formato y video_id; usa https://youtu.be/<video_id>
    # Usa telegram_callback.crear_callback_telegram(..., loop=...) como estado_callback
    # Programa el envío con asyncio.run_coroutine_threadsafe()
    # Envía el archivo si no supera 50 MB
```

---

## 6. templates/index.html - Interfaz Web

**Ubicación:** `app/templates/index.html`

### Estructura HTML

```html
<body>
    <h1>Descargador MP3</h1>
    
    <form id="formulario">
        <!-- Formulario de entrada -->
        <input type="text" id="url" name="url">
        <select id="formato">
            <option value="mp3">MP3</option>
            <option value="mp4">MP4</option>
        </select>
        <button type="submit">Procesar</button>
    </form>
    
    <div id="loading">
        <!-- Pantalla de carga -->
    </div>
    
    <div id="resultado">
        <!-- Resultado con botón de descarga -->
    </div>
</body>
```

### JavaScript (AJAX + Polling)

```javascript
function iniciarDescarga(event) {
    event.preventDefault();

    const url = document.getElementById('url').value;
    const formato = document.getElementById('formato').value;
    if (!url) return;

    sessionId = "";
    sessionStorage.removeItem('sessionId');
    mostrarCarga();

    fetch('/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
            'X-Requested-With': 'XMLHttpRequest'
        },
        body: 'url=' + encodeURIComponent(url) + '&formato=' + encodeURIComponent(formato)
    })
    .then(response => response.json())
    .then(data => {
        if (data.error) {
            mostrarError(data.error);
        } else if (data.session_id) {
            sessionId = data.session_id;
            sessionStorage.setItem('sessionId', sessionId);
            verificarEstado();
        }
    })
    .catch(() => mostrarError('Error al iniciar la descarga'));

    return false;
}

function verificarEstado() {
    if (!sessionId) return;

    fetch('/estado_descarga?session_id=' + sessionId)
    .then(response => response.json())
    .then(data => {
        if (data.estado === 'completado' && data.archivo) {
            ocultarCarga();
            document.getElementById('formulario').style.display = 'block';
            document.getElementById('enlace-descarga').style.display = 'block';
            document.getElementById('btn-descargar').href = data.archivo;
            sessionStorage.removeItem('sessionId');
            sessionId = "";
        } else if (data.estado === 'error') {
            mostrarError(data.archivo || 'Error desconocido');
        } else if (data.estado === 'descargando') {
            setTimeout(verificarEstado, 3000);
        } else if (data.estado === 'en_cola') {
            setTimeout(verificarEstado, 5000);
        } else {
            setTimeout(verificarEstado, 2000);
        }
    })
    .catch(() => setTimeout(verificarEstado, 2000));
}
```

---

## Resumen

| Archivo | Función principal |
|---------|------------------|
| `start.py` | Iniciar servicios (Flask, Telegram, limpieza) y vigilar procesos |
| `app.py` | Servidor web y API REST |
| `cola_descargas.py` | Gestionar cola de descargas por proceso (threading) |
| `gestion_download.py` | Descargar videos con yt-dlp (FFmpeg del sistema) |
| `archivos.py` | Limpieza y renombrado de archivos |
| `telegram_bot.py` / `telegram_callback.py` | Bot de Telegram y envío de callbacks |
| `acceso.py` / `admin.py` | Control de acceso y administración de usuarios |
| `logging_config.py` / `cola_logs.py` | Configuración y logs de la cola |
| `rutas.py` / `urls.py` | Rutas base y validación compartida de URLs |
| `index.html` | Interfaz web con AJAX y polling |

---

## Siguiente paso

Para ver cómo configurar el proyecto, lee [Configuración](configuracion.md).
