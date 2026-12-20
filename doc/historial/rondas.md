# Rondas de ejecución — mejoras del proyecto

Plan derivado de `doc/historial/pendientes.md`, contrastado con el código actual.
Cada ronda es pequeña, independiente en lo posible y tiene su propia
validación. No se modifica código ni se crean ramas sin autorización.

Las rondas 1–5 están hechas. La auditoría de `doc/historial/pendientes.md` queda
cerrada; el build Docker quedó pendiente de validar en un entorno con acceso
a los repositorios apt (en el sandbox de ejecución dieron 403).

Las rondas **6–14** están hechas (77 tests OK): salen de los nuevos
pendientes 16–30 añadidos en `doc/historial/pendientes.md` tras la auditoría de
reorganización y limpieza.

## Decisiones por defecto

Estas decisiones permiten ejecutar el plan sin bloqueos. Si alguna no te
convence, se cambia antes de empezar esa ronda.

1. **Cola (#3):** se acepta “una cola por proceso” y se documenta el límite
   real (`2 × MAX_COLA_DESCARGAS` en `MODO=ambos`). No se construye una cola
   única entre procesos. Las colisiones de archivo se evitan con un sufijo
   único por petición, no solo con `%(id)s`.
2. **FFmpeg (#10):** se usa el `ffmpeg` del sistema (`apt`) y se elimina
   `imageio[ffmpeg]`.
3. **Tests (#12):** se elimina `esperar_resultado()` y su `Event`; el test se
   reescribe usando el callback de finalización.
4. **Root (#14):** en esta fase solo se elimina `start.sh`. El contenedor
   sigue como root; usuario no-root queda como mejora futura documentada.
5. **Reinicio (#9):** no se añade `restart: unless-stopped` todavía. Con la
   vigilancia de procesos, un token inválido haría bucle de reinicios.
6. **Tests locales (#8):** se porta lo útil de `app/tests/test_admin_full.py`
   a `tests/test_admin.py`; después se borra `app/tests/`.
7. **Documento yt-dlp (#15):** se mueve `varios/Documetnacion_yt_dlp.txt` a
   `doc/yt-dlp-referencia.txt` (corrigiendo el nombre) salvo que esté vacío.

## Reglas comunes de ejecución

- Crear cada rama desde `develop` solo con autorización expresa.
- No hacer `git add`/`commit` salvo mediante el flujo autorizado.
- Todos los tests nuevos usan `tempfile`; nunca escriben en `downloads/`,
  `config/` ni `logs/` reales.
- Los tests que necesiten `yt_dlp`, `dotenv`, `flask`, `telegram` o
  `imageio` deben registrar stubs mínimos si el paquete no está instalado,
  como ya hacen `tests/test_cola_descargas.py` y `tests/test_gestion_download.py`.
- Comando base de validación tras cada ronda:

```bash
python -m unittest discover -s tests -v
```

Debe terminar con `OK` (0 fallos). Si el entorno no tiene Flask,
`tests/test_app.py` fallará por importación: instalar Flask en el entorno
de pruebas o ejecutar dentro de la imagen Docker antes de dar la ronda por
buena.

- Revisión rápida de sintaxis:

```bash
python -m compileall -q app tests
```

- No debe quedar ningún `/app` literal en código Python de `app/`:

```bash
grep -rn "/app" app --include='*.py'
```

(Solo se permiten rutas en `Dockerfile`, `docker-compose.yml` y docs.)

---

## Ronda 1 — Arranque local y rutas únicas (#1) — HECHA

**Objetivo:** que `cd app && python start.py` funcione sin `/app`, que todos
los módulos usen la misma base y que el logger de acceso nunca tumbe el bot.

**Cambios:**

1. Crear `app/rutas.py`:
   - `BASE_DIR = Path(__file__).resolve().parent`
   - `DOWNLOADS_DIR = BASE_DIR / "downloads"`
   - `LOGS_DIR = Path(os.environ.get("LOG_DIR", BASE_DIR / "logs"))`
   - `CONFIG_DIR = BASE_DIR / "config"`
2. `app/start.py`: quitar `os.chdir('/app')` del nivel de módulo; hacer
   `os.chdir(BASE_DIR)` dentro de `main()`/`if __name__ == '__main__'` y
   `load_dotenv(BASE_DIR / '.env')`.
3. `app/acceso.py`: sustituir `CARPETA_CONFIG`, `CARPETA_LOGS`,
   `ARCHIVO_USUARIOS` y `ARCHIVO_LOG` por valores derivados de `rutas.py`.
   Mantener nombres globales para que los tests puedan parchearlos.
4. `app/acceso.py::_obtener_logger()`: envolver creación de carpeta y
   `TimedRotatingFileHandler` en `try/except OSError`; si falla, usar
   `/tmp/access.log`. Nunca propagar `FileNotFoundError`.
5. `app/cola_logs.py`: usar `LOGS_DIR` como valor por defecto manteniendo
   override `LOG_DIR`; fallback `/tmp/cola_descargas.log` si falla.
6. `app/gestion_download.py`: `borrar_archivos()` opera sobre
   `DOWNLOADS_DIR` absoluto; `outtmpl` usa `DOWNLOADS_DIR` absoluto.
7. `app/app.py`: `DIRECTORIO_DESCARGAS` desde `DOWNLOADS_DIR`;
   `ruta_descarga_segura` sigue resolviendo rutas relativas contra `BASE_DIR`
   o `DOWNLOADS_DIR` de forma coherente.
8. `load_dotenv(BASE_DIR / '.env')` en los módulos que lo usen.

**Tests nuevos/ajustados:**

- `tests/test_rutas.py`:
  - `BASE_DIR` termina en `app` y no es `/app`.
  - `ARCHIVO_USUARIOS` y `ARCHIVO_LOG` cuelgan de `BASE_DIR` (salvo override
    de entorno).
  - Con `LOG_DIR` temporal se escribe ahí.
- `tests/test_acceso.py` (base para ronda 4):
  - Si `CARPETA_LOGS` apunta a una ruta imposible (p. ej. un archivo como
    padre), `_obtener_logger()` no lanza y devuelve un logger operativo.

**Validación manual:**

```bash
cd app
python -c "import rutas; print(rutas.BASE_DIR)"
# debe imprimir .../descargador_mp3/app
```

- En una máquina sin `/app` (o sandbox) arrancar en local con `MODO=web` y
  comprobar que Flask levanta; `MODO=telegram` sin dependencias de Telegram
  puede fallar por importación, pero no por `chdir('/app')`.
- `python -m unittest discover -s tests -v` → OK.

**Criterio de hecho:** ningún módulo Python de `app/` contiene `/app`;
`acceso` no puede lanzar excepción al crear el logger.

---

## Ronda 2 — Validación de URLs YouTube compartida (#2) — HECHA

**Objetivo:** una sola regla de URL para web y Telegram; Telegram deja de
aceptar dominios arbitrarios.

**Cambios:**

1. Crear `app/urls.py`:
   - `HOSTS_YOUTUBE = ('youtube.com', 'youtu.be', 'youtube-nocookie.com')`
   - `es_url_youtube(url)`: esquema `http/https`, hostname existente y host
     igual o subdominio de `HOSTS_YOUTUBE`.
   - `extraer_video_id(url)`: `urlparse`; soporta
     `youtube.com/watch?v=<id>`, `youtu.be/<id>`, `/shorts/<id>`,
     `/embed/<id>`, `/live/<id>`; valida `^[A-Za-z0-9_-]{11}$`; devuelve
     `None` si no hay id válido.
2. `app/app.py`: importar `es_url_youtube` desde `urls.py`; borrar copia
   local y `HOSTS_YOUTUBE`.
3. `app/telegram_bot.py`:
   - Sustituir `URL_PATTERN` y `YOUTUBE_VIDEO_PATTERN` por `urls.py`.
   - `handle_message`: rechazar si `not es_url_youtube(texto)` o si
     `extraer_video_id(texto)` es `None` (playlist suelta incluida).
   - Guardar en `callback_data` solo `formato|video_id` con id válido.
   - `handle_callback`: validar `formato in ('mp3', 'mp4')` y que
     `video_id` cumpla el patrón de 11 caracteres; si no, responder error y
     no encolar.
   - Construir URL canónica `https://youtu.be/<video_id>` (base para quitar
     `url_cache` en ronda 3).
4. Tests:
   - `tests/test_urls.py` con casos válidos (watch, youtu.be con query,
     shorts, embed, youtube-nocookie, subdominio `m.`) y rechazados
     (`https://example.com/algo`, `youtube.com.evil.com`, `ftp://`, sin
     host, playlist sin vídeo, id de longitud incorrecta).

**Validación:**

```bash
python -m unittest tests.test_urls -v
python -m unittest discover -s tests -v
```

- Prueba manual/unitaria de `handle_message` con `https://example.com/algo`:
  responde “URL no parece válida” y no encola.
- Revisar que `app.py` y `telegram_bot.py` no tienen regex de URL duplicadas.

**Criterio de hecho:** cualquier URL no YouTube es rechazada en ambos
canales; no se puede encolar `video_id=None`.

---

## Ronda 3 — Robustez de ejecución y concurrencia (#3, #5, #6, #7) — HECHA

**Objetivo:** evitar colisiones de archivos entre workers, no bloquear la cola
al subir a Telegram, detectar la muerte de cualquier proceso hijo y acotar los
diccionarios en memoria.

**Cambios:**

### Cola: alcance real y evitar colisiones (#3)

1. `app/gestion_download.py::download_mp3()`:
   - Generar un token único por llamada (`uuid.uuid4().hex[:8]`).
   - `outtmpl` absoluto:
     `DOWNLOADS_DIR / f"%(title)s_%(id)s_{token}.%(ext)s"`.
   - No cambiar `renombrar_archivo()` salvo lo necesario para el path
     absoluto; sigue devolviendo la ruta final real.
2. Documentación:
   - `doc/arquitectura.md`: un worker/cola por proceso; en `MODO=ambos` hay
     dos workers y el límite efectivo es `2 × MAX_COLA_DESCARGAS`.
   - `doc/flujo-de-datos.md` y `doc/configuracion.md`: reflejar lo mismo.
   - `README.md`: nota breve si menciona una única cola.
3. Tests:
   - `tests/test_gestion_download.py`: dos llamadas a `download_mp3()` con
     el mismo vídeo simulado generan `outtmpl` distintos, absolutos, con
     `%(id)s` y el token único; `ffmpeg_location` se ajusta en ronda 5.
   - Mantener los tests de reintento 403 sin depender de nombres fijos.

### Callback de Telegram no bloqueante y loop correcto (#5)

1. `app/telegram_bot.py`:
   - Variable de módulo `_bot_loop = None`.
   - En `iniciar_bot()` (o `main()`) guardar
     `_bot_loop = asyncio.get_running_loop()` antes de `run_polling`.
   - `crear_callback_telegram(..., loop=None)`:
     - El callback síncrono no llama a `asyncio.run`.
     - Usa `asyncio.run_coroutine_threadsafe(coro, loop_objetivo)` y
       retorna inmediatamente.
     - Añade `future.add_done_callback(...)` para loguear excepciones con
       `traceback`/`print` claro (estado, user_id, chat_id).
   - Dentro de la coroutine, si falla el envío del archivo, intentar avisar
     con `send_message` de error; si también falla, registrar el error.
   - Mantener ramas de estado que sí existen (`avance_cola`, `completado`);
     las ramas muertas se quitan en ronda 4.
   - Pasar `_bot_loop` (o `loop` inyectable) al crear el callback desde
     `handle_callback`.
2. Tests nuevos `tests/test_telegram_callback.py` (con stubs de
   `telegram` si no está instalado):
   - Loop real en hilo secundario; coroutine falsa que espera un evento.
     El callback síncrono retorna en menos de ~0,2 s mientras la coroutine
     sigue viva; al liberar el evento, la coroutine termina.
   - Si la coroutine lanza excepción, el callback no propaga la excepción
     y se registra el fallo.
   - Sin loop disponible, el callback no revienta y registra error.

### Supervisión de todos los procesos (#6)

1. `app/start.py`:
   - Extraer función `esperar_procesos(procesos, intervalo=1.0)` (o bucle en
     `main`) que comprueba `p.is_alive()` de todos.
   - Si alguno muere: imprimir nombre y `exitcode`, terminar los vivos
     (`terminate()`, `join(timeout=5)`) y salir con código 1.
   - Mantener `KeyboardInterrupt` con apagado ordenado y salida 0.
   - En `proceso_telegram`: si falta `TELEGRAM_BOT_TOKEN` o `iniciar_bot()`
     falla de forma fatal, salir con código distinto de 0.
2. `app/telegram_bot.py`: no tragar el error fatal de configuración en
   `iniciar_bot()`/`main()`; imprimir mensaje claro y relanzar o `sys.exit(1)`.
   Asegurar una única comprobación de `TOKEN` (coordinar con la limpieza de
   ronda 4).
3. Tests (si se extrae `esperar_procesos`):
   - `tests/test_start.py` con procesos falsos: uno vivo y otro muerto;
     devuelve/identifica el muerto y no espera indefinidamente.

### Diccionarios en memoria sin fuga (#7)

1. `app/app.py`:
   - Añadir `creado: time.time()` a cada entrada de `estados_descarga`
     (incluidas las actualizaciones de completado, conservando o renovando
     el timestamp de forma explícita).
   - Función `_purgar_estados(ahora=None)`:
     - Estados activos (`en_cola`, `avance_cola`, `descargando`) caducan a
       las 6 h.
     - Estados terminados (`completado`, `error`) caducan a las 2 h
       (alineado con el borrado de archivos).
     - Se llama al inicio de cada POST a `/` y de `/estado_descarga`.
   - No usar el hilo de limpieza de `start.py` para esto: vive en otro
     proceso y no ve estos diccionarios.
2. `app/telegram_bot.py`:
   - Eliminar `url_cache` y `user_sessions`.
   - El callback usa `video_id` validado y URL canónica; ya no hay caché que
     crezca.
3. Tests:
   - `tests/test_app.py`: insertar estados con `creado` antiguo y comprobar
     que desaparecen tras consultar `/estado_descarga` o hacer POST; un
     estado reciente sigue visible.
   - Test de que dos peticiones con el mismo vídeo no dependen de caché en
     Telegram (validación por `video_id`).

**Validación:**

```bash
python -m unittest tests.test_gestion_download tests.test_telegram_callback \
  tests.test_start tests.test_app -v
python -m unittest discover -s tests -v
```

- Inspección: dos `outtmpl` capturados en el test no son iguales.
- Simulación de dos descargas concurrentes con `YoutubeDL` falso que
  escriban en el `outtmpl` recibido: ambos archivos coexisten.
- Prueba con cola: dos descargas simuladas; la primera deja el callback
  “subiendo” con un evento bloqueado; la segunda debe empezar antes de
  liberar el evento.
- Prueba manual de supervisión:

```bash
cd app
MODO=ambos TELEGRAM_BOT_TOKEN= timeout 15 python start.py; echo "exit=$?"
```

Debe terminar en pocos segundos con `exit` distinto de 0 y un log que
indique que cayó el servicio `telegram` (o el que falle primero por
dependencias).

**Criterio de hecho:** peticiones simultáneas del mismo título nunca
comparten archivo destino; docs no prometen una cola global inexistente; el
callback de Telegram retorna sin esperar la subida y no usa `asyncio.run`
desde el hilo worker; ningún proceso hijo muere en silencio mientras el padre
sigue vivo; ninguna estructura global de Flask o Telegram crece sin cota
temporal.

---

## Ronda 4 — Acceso, estados y limpieza (#4, #8, #11, #12, #13) — HECHA

**Objetivo:** corregir la autorización en callbacks, unificar estados y
posición en web y Telegram, eliminar código muerto y versionar los tests de
administración.

**Cambios:**

### Decorador de autorización y callback de Telegram (#4)

1. `app/acceso.py::requiere_autorizacion`:
   - Cambiar `hasattr(update, "message")` por `update.message is not None`.
   - Cambiar `hasattr(update, "callback_query")` por
     `update.callback_query is not None`.
   - Para `chat_id`, usar `getattr(update.effective_chat, "id", None)` si
     `effective_chat` no es `None`.
   - Mantener el mismo comportamiento: bloqueado registra y responde; en
     callback hace `answer()` y `message.reply_text`; permitido registra y
     llama al handler.
2. `app/telegram_bot.py::handle_callback`:
   - Aplicar `@requiere_autorizacion`.
   - Borrar comprobación manual de `es_usuario_autorizado`,
     `registrar_intento_bloqueado`, `registrar_acceso_permitido` y el import
     interno repetido.
   - Mantener `query.answer()` solo en el camino autorizado (el decorador ya
     responde al no autorizado).

### Estados web, código muerto y posición coherente (#11, #13)

1. `app/app.py`:
   - `estado_callback_web`: manejar solo `completado` (éxito/error); borrar
     ramas `en_cola`, `avance_cola`, `descargando`.
   - `/estado_descarga`: si el estado guardado no es `completado`/`error`,
     derivar de `cola_descargas.obtener_posicion(session_id)`:
     - `> 0` → `en_cola` con `posicion`
     - `== 0` → `descargando` con `posicion = 0`
     - `< 0` → `desconocido`
   - Quitar imports sin uso (`render_template_string`, `threading`,
     `borrar_archivos`) y variables no usadas en `render_template`
     (`posicion_cola`, `session_id` si la plantilla no las usa).
   - Mensaje no-AJAX tras POST: si `posicion == 0` procesando;
     si `> 0`, `Posición: {posicion + 1}` para concordar con la UI.
2. `app/templates/index.html`:
   - Eliminar la rama JS `avance_cola`.
   - Mostrar posición 1-based: `en_cola` → `Posición en cola: data.posicion + 1`.
     `descargando` sigue mostrando “siendo procesada”.
3. `app/telegram_bot.py`:
   - En mensajes de cola mostrar `posicion + 1` (mantener); en
     `handle_callback` el mensaje inicial de posición usa también
     `posicion + 1`.
   - Quitar ramas `en_cola`/`descargando` del callback de completado.
4. Tests:
   - `tests/test_app.py`: `/estado_descarga` devuelve `descargando`,
     `en_cola` con posición, `completado` con URL `/descargar?...` y
     `desconocido`; `avance_cola` no existe como estado emitido.
   - Ajustar cualquier test que asuma posición 0-based en mensajes.

### Limpieza de código muerto y duplicado (#12)

1. `app/telegram_bot.py`:
   - Quitar `normalizar_url`, `user_sessions` (si queda), imports sin uso
     (`es_admin`, `buscar_nombre_por_id`), imports repetidos y doble
     comprobación de `TOKEN` (coordinar con ronda 3).
2. `app/admin.py`:
   - Quitar imports sin uso (`re`, `Optional`, `InlineKeyboardButton`,
     `InlineKeyboardMarkup`, `es_control_acceso_activo`),
     `validar_user_id` duplicado y `user_display` sin uso.
   - Dejar que `anadir_usuario`/`eliminar_usuario` devuelvan el error de
     validación; mostrar ese mensaje al usuario en vez de duplicar reglas.
3. `app/acceso.py`:
   - Quitar `user_display` sin uso en `registrar_intento_bloqueado` y
     funciones sin llamadas `obtener_ruta_config` / `obtener_ruta_log`.
4. `app/gestion_download.py`:
   - Quitar `re.sub(r'\|', ...)` duplicado, f-string sin efecto y líneas en
     blanco finales.
5. `app/cola_descargas.py` + `tests/test_cola_descargas.py`:
   - Eliminar `esperar_resultado()`, `evento_listo`, `resultado` si solo
     servían para ese método.
   - Reescribir el test de “cola llena” usando un callback que marque un
     `threading.Event` al completarse; conservar la cobertura de límite de
     cola y posición.

### Tests de administración y acceso versionados (#8)

1. Revisar `app/tests/test_admin_full.py` y portar sus casos útiles a
   `tests/test_admin.py`:
   - `admin_command` con usuario no admin → rechazo.
   - `/admin add` válido e inválido (id, nombre, duplicado).
   - `/admin remove` válido, inexistente y con id inválido.
   - `/admin list`.
   - Todo con `tempfile`, parcheo de rutas de `acceso`, `TELEGRAM_ADMIN_ID`
     y stubs de `telegram` si no está instalado.
2. Completar `tests/test_acceso.py`:
   - `anadir_usuario`/`eliminar_usuario`/`listar_usuarios` con `tempfile` y
     parcheo de `ARCHIVO_USUARIOS`, `ARCHIVO_LOG`, `CARPETA_LOGS`,
     `CARPETA_CONFIG`; limpiar `_obtener_usuarios_raw.cache_clear()` y
     `_logger` en `setUp/tearDown`.
   - Validaciones: id no numérico, longitud 7–12, nombre vacío/corto/largo,
     duplicado, eliminar inexistente; `eliminar_usuario` valida longitud
     igual que `anadir_usuario`.
   - `es_admin` con/sin `TELEGRAM_ADMIN_ID`.
   - Decorador con `SimpleNamespace`/fakes y `AsyncMock`:
     - `CONTROL_ACCESO=S`, usuario autorizado, update con mensaje → llama al
       handler y registra acceso.
     - Usuario no autorizado con mensaje → responde rechazo y no llama.
     - Usuario no autorizado con `callback_query` (y `message=None`) → no
       lanza `AttributeError`, responde y no llama.
     - Usuario autorizado con callback → llama al handler.
     - `CONTROL_ACCESO=N` → pasa siempre.
3. Borrar `app/tests/` una vez que los casos estén portados y pasen (es
   carpeta ignorada por Git; confirmar antes de borrar).

**Validación:**

```bash
python -m unittest tests.test_acceso tests.test_admin tests.test_app \
  tests.test_cola_descargas -v
python -m unittest discover -s tests -v
python -m compileall -q app tests
test ! -d app/tests
grep -rn "/workspace" tests || true
git diff --stat
```

- Revisión manual del HTML: no quedan referencias a `avance_cola` ni
  variables pasadas sin usar.
- `git diff --stat` debe mostrar reducción neta de líneas.
- No eliminar manejo de errores ni validaciones existentes (salvo la copia
  explícita de `admin.py`).
- Nada en `tests/` contiene rutas absolutas fijas.

**Criterio de hecho:** el decorador funciona con ambos tipos de update y
`handle_callback` no tiene copia manual de la regla; web y Telegram muestran
el mismo número para la misma solicitud; no hay ramas de estado inalcanzables;
suite completa en verde y sin imports/variables muertas señaladas en la
auditoría; no queda ningún test relevante fuera de Git ni con rutas fijas.

---

## Ronda 5 — Empaquetado y documentación (#9, #10, #14 parcial, #15) — HECHA

**Objetivo:** una sola copia de FFmpeg, configuración Docker limpia sin
duplicados y documentación coherente con el proyecto real.

**Cambios:**

### FFmpeg único del sistema (#10)

1. `app/Dockerfile`: quitar `'imageio[ffmpeg]'` del `pip install`; mantener
   `apt-get install ffmpeg`.
2. `app/gestion_download.py`:
   - Quitar `from imageio_ffmpeg import get_ffmpeg_exe` y `ffmpeg_path`.
   - Quitar `'ffmpeg_location'` (yt-dlp encuentra `ffmpeg`/`ffprobe` en
     `PATH`) o fijarlo a `'ffmpeg'` si se prefiere explícito.
   - Actualizar comentario de cabecera para indicar `apt install ffmpeg`.
3. Tests: quitar stubs de `imageio_ffmpeg` en
   `tests/test_cola_descargas.py` y `tests/test_gestion_download.py`.
4. Docs: actualizar `README.md` y docs de instalación local:
   `sudo apt install ffmpeg` y pip sin `imageio[ffmpeg]`.
5. Comprobar que `import gestion_download` funciona con `yt_dlp` disponible
   y sin `imageio_ffmpeg` instalado.

### Docker, Compose y plantilla `.env` única (#9, #14 parcial)

1. `app/docker-compose.yml`: quitar `version: '3.8'` y el bloque
   `environment` (`FLASK_APP`, `FLASK_ENV`). Mantener volúmenes y puerto.
2. Eliminar `app/.env.example`; conservar `app/config/.env.example` como
   única plantilla (revisar que incluya `MODO`, `TELEGRAM_BOT_TOKEN`,
   `CONTROL_ACCESO`, `TELEGRAM_ADMIN_ID`, `MAX_COLA_DESCARGAS`).
3. `app/Dockerfile`: sustituir `MAINTAINER` por
   `LABEL org.opencontainers.image.authors="IgnacioGovantes <ignaciogovo@gmail.com>"`;
   cambiar `CMD ["./start.sh"]` por `CMD ["python", "start.py"]`; quitar
   `RUN chmod +x start.sh`.
4. Borrar `app/start.sh`.
5. Dejar constancia en docs de que usuario no-root queda pendiente.

### Documentación, ejemplos y cierre (#15)

1. `AGENTS.md`: estructura real (`app/`, `tests/`, `doc/`), dos procesos,
   dependencias actuales (`flask`, `yt-dlp`, `python-telegram-bot`,
   `python-dotenv`, `nest-asyncio`, `ffmpeg` del sistema), comandos de test
   reales.
2. `app/config/usuarios_autorizados.txt.example`: corregir comentario en
   ruso.
3. Mover `varios/Documetnacion_yt_dlp.txt` a `doc/yt-dlp-referencia.txt`
   (si tiene contenido útil); actualizar o borrar referencias si existían.
4. Actualizar `doc/arquitectura.md`, `doc/componentes-codigo.md`,
   `doc/configuracion.md`, `doc/flujo-de-datos.md`, `doc/interfaz-web.md`,
   `doc/telegram-bot.md` con los cambios de las rondas anteriores
   (validación URL, cola, callback, estados, FFmpeg, Compose).
5. Opcional: marcar en `doc/historial/pendientes.md` el estado “resuelto” por ronda o
   dejar una nota de cierre.

**Validación:**

```bash
python -m unittest discover -s tests -v
python -m compileall -q app tests
grep -rn "imageio" app tests README.md doc || true
cd app && docker compose config

cd app
docker compose build
docker compose run --rm downloader_mp3-flask ffmpeg -version
docker compose run --rm downloader_mp3-flask \
  python -c "import gestion_download, yt_dlp; print('ok')"
docker compose up -d
docker compose logs --tail=50
# peticiones reales:
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:5000/          # 200
curl -s -o /dev/null -w "%{http_code}\n" -X POST \
  -d "url=https://example.com/algo&formato=mp3" http://127.0.0.1:5000/   # 400
curl -s "http://127.0.0.1:5000/estado_descarga?session_id=noexiste"      # desconocido
curl -s -o /dev/null -w "%{http_code}\n" \
  "http://127.0.0.1:5000/descargar?archivo=../.env"                      # 404
docker compose down
```

- El grep de `imageio` debe quedar vacío en dependencias; puede quedar texto
  histórico si se decide, pero mejor eliminarlo.
- `docker compose config` sin aviso de `version` obsoleta.
- La app responde y los logs no muestran errores de arranque.
- Todos los tests en `OK`; no hay secretos ni `.env` versionados; no hay
  archivos de root nuevos si se ejecutó en sandbox controlado (el usuario
  no-root queda fuera de alcance).

**Criterio de hecho:** una sola copia de ffmpeg; tests y build pasan sin
`imageio`; un único `.env.example`; Compose sin restos obsoletos; `start.sh`
eliminado y contenedor arrancando; documentación coherente con el código y
suite + smoke test Docker en verde.

---

## Matriz de trazabilidad

| Pendiente | Ronda | Validación principal |
|---|---|---|
| 1 Rutas `/app` | R1 | `test_rutas`, logger fallback, arranque local |
| 2 URL Telegram | R2 | `test_urls`, rechazo `example.com` |
| 3 Dos colas / colisiones | R3 | `outtmpl` único, docs actualizadas |
| 4 Decorador callback | R4 | `test_acceso` con mensaje y callback |
| 5 Callback bloqueante | R3 | `test_telegram_callback`, cola no bloqueada |
| 6 Vigilar procesos | R3 | arranque sin token devuelve exit≠0 |
| 7 Fugas de memoria | R3 | `test_app` purga, sin `url_cache` |
| 8 Tests acceso/admin | R4 | `test_acceso`, `test_admin`, sin `app/tests` |
| 9 Compose/env/Dockerfile | R5 | `docker compose config/build/up` |
| 10 FFmpeg duplicado | R5 | tests sin stub imageio, build Docker |
| 11 Código muerto web | R4 | `test_app`, revisión template |
| 12 Código muerto varios | R4 | suite verde, diff neto negativo |
| 13 Posición cola | R4 | misma posición web/Telegram |
| 14 Root/start.sh | R5 | `start.sh` eliminado; root documentado |
| 15 Docs/ejemplos | R5 | revisión docs + smoke final |

## Orden de ejecución recomendado

`R1 → R2 → R3 → R4 → R5`

R1–R5 completadas en orden. La suite de tests (61 tests) pasa en el entorno
de validación local; el build Docker queda pendiente de un entorno con red
para `apt`.

## Qué queda fuera de este plan

- Cola única real entre procesos (requiere servicio/IPC aparte).
- Contenedor no-root con UID/GID configurables.
- `restart: unless-stopped` y healthcheck de Docker.
- Pruebas reales de descarga con YouTube o envío con Telegram (requieren
  credenciales y red; quedan como validación manual).

---

# Rondas 6–14 — Reorganización y limpieza (HECHAS)

Salen de los puntos 16–30 de `doc/historial/pendientes.md`. Son pequeñas e independientes
en lo posible y no se implementan sin autorización.

## Ronda 6 — Seguridad de datos y contenedor (#16, #18, #19) — HECHA
**Objetivo:** no copiar datos locales a la imagen, no borrar descargas activas y no publicar la web en todas las interfaces.
**Cambios:** crear `app/.dockerignore` (`.env`, `downloads/`, `logs/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `config/usuarios_autorizados.txt`); en `borrar_archivos()` ignorar `.part`/temporales y borrar solo medios finales de más de 2 h; publicar `127.0.0.1:5000:5000` y documentar proxy con auth para remoto.
**Tests/validación:** `tests/test_gestion_download.py` (`.part` viejo no se borra, final viejo sí); `tests/test_docker_config.py` (`.dockerignore`, puerto localhost); `unittest discover`; `docker compose config` y smoke de build sin secretos.
**Hecho:** la imagen no incluye datos locales, la limpieza respeta descargas activas y la web solo escucha en localhost.

## Ronda 7 — Acceso y cola robustos (#17, #20) — HECHA
**Objetivo:** que la lista de autorizados no se corrompa y que dos peticiones del mismo usuario no se pisen.
**Cambios:** en `acceso.py`, `split("|", 1)`, rechazar `|` en nombres y reescribir con temporal + `os.replace()` conservando comentarios; en `cola_descargas.py`, id único por solicitud para `solicitudes`/limpieza manteniendo `user_id` en logs y `obtener_posicion()` web; decidir si se permiten o rechazan dos solicitudes activas del mismo usuario.
**Tests/validación:** `tests/test_acceso.py` (nombre con `|`, conservar comentarios, fallo de escritura no vacía el original); `tests/test_cola_descargas.py` (mismo `user_id` con dos solicitudes y posiciones correctas); `unittest discover`.
**Hecho:** el archivo de usuarios sobrevive a fallos y dos descargas del mismo usuario no comparten estado interno.

## Ronda 8 — API web clara y sin rutas internas (#21, #30) — HECHA
**Objetivo:** respuestas coherentes en AJAX/formulario y no exponer rutas absolutas.
**Cambios:** cola llena devuelve HTTP 400 también en AJAX; el POST no-AJAX muestra el error en `index.html` o devuelve texto claro (no calcular `mensaje` y descartarlo); `/estado_descarga` devuelve `downloads/...` o solo el nombre, no `/app/downloads/...`.
**Tests/validación:** `tests/test_app.py` (cola llena AJAX 400, no-AJAX con mensaje, estado completado sin `%2Fapp%2F`, descarga con ruta relativa); `unittest discover`.
**Hecho:** los errores de cola tienen status y mensaje correctos y la API no filtra rutas del sistema.

## Ronda 9 — Build Docker reproducible y rápido (#22) — HECHA
**Objetivo:** separar dependencias del código y fijar versiones.
**Cambios:** crear `app/requirements.txt` con versiones fijadas (yt-dlp con actualización explícita); en `Dockerfile` copiar solo `requirements.txt` antes de `pip install` y después `COPY . /app`; documentar cómo actualizar.
**Tests/validación:** cambiar un `.py` y comprobar que la capa de `pip` se reutiliza; `docker compose build`; `unittest discover`; verificar que no quedan instalaciones sueltas en el Dockerfile.
**Hecho:** el build instala dependencias antes del código y las versiones están en un solo archivo.

## Ronda 10 — Logging único y reintento 403 robusto (#23, #24) — HECHA
**Objetivo:** eliminar el logger duplicado y no depender solo del texto exacto del 403.
**Cambios:** un solo helper de logger con rotación/fallback para `acceso.py` y `cola_logs.py`, evitando que dos procesos roten el mismo archivo (archivos separados o escritura sin rotación concurrente); constante de clientes de reintento y detección de 403 por estado HTTP de la excepción, con el texto como fallback.
**Tests/validación:** `tests/test_logging.py` o casos en `test_acceso.py` (logger único, `LOG_DIR`, fallback `/tmp`); `tests/test_gestion_download.py` (403 con texto distinto reintenta, error no 403 no); `unittest discover`.
**Hecho:** una sola configuración de logs sin rotación concurrente insegura y reintento que reconoce 403 por estado.

## Ronda 11 — Código muerto y responsabilidades (#26, #27) — HECHA
**Objetivo:** quitar ruido y separar funciones de módulos mezclados sin añadir capas.
**Cambios:** borrar `SolicitudDescarga.callback`/parámetro `callback` sin uso, imports `datetime`/`timedelta`, `user_id` sin usar en `handle_message` y bloque `__main__` hardcodeado; separar limpieza/renombrado de `gestion_download.py` (p. ej. `app/archivos.py`), mantener handlers Telegram separados del sender de callbacks y usar el logger único de R10.
**Tests/validación:** actualizar imports/parches en `test_gestion_download.py` y `test_cola_descargas.py`; `unittest discover`; grep sin restos de `callback` muerto.
**Hecho:** suite en verde sin APIs muertas ni imports sin usar.

## Ronda 12 — Interfaz web local y en español (#28) — HECHA
**Objetivo:** que la web funcione sin CDNs externos.
**Cambios:** quitar o hacer locales Google Fonts, unpkg y GIF externo (usar `app/static/` si se conservan); cambiar `lang="en"` a `lang="es"`.
**Tests/validación:** `tests/test_app.py` (`GET /` sin `fonts.googleapis.com`, `unpkg.com`, `i.gifer.com`; contiene `lang="es"`); revisión visual sin red externa.
**Hecho:** la página carga estilos/estado sin peticiones a terceros.

## Ronda 13 — Tests sin duplicados y cobertura de validación (#29) — HECHA
**Objetivo:** reducir duplicación y cubrir rechazos de Telegram.
**Cambios:** centralizar stubs de `telegram`, `yt_dlp`, `dotenv` y helpers en un módulo de tests; añadir tests de `handle_callback` (`data` sin `|`, formato inválido, `video_id` inválido), `handle_message` con URL no YouTube rechazada y con URL válida mostrando botones.
**Validación:** `python -m unittest tests.test_telegram_callback tests.test_admin tests.test_acceso -v`; `python -m unittest discover -s tests -v`.
**Hecho:** stubs sin repetición innecesaria y ramas de rechazo cubiertas.

## Ronda 14 — Documentación para usuarios nuevos (#25) — HECHA
**Objetivo:** un punto de entrada claro y separar el historial interno.
**Cambios:** README como quickstart único (requisitos, `.env`, compose, uso web/Telegram, enlaces a configuración/arquitectura/desarrollo); quitar tablas duplicadas con `doc/configuracion.md`; mover o borrar `doc/rondas.md` y `doc/historial/pendientes.md` de las guías de usuario; actualizar `doc/INDICE.md`.
**Validación:** revisar enlaces relativos y ausencia de tablas/referencias duplicadas; `python -m unittest discover -s tests -v` sigue en verde sin cambios de código.
**Hecho:** un usuario nuevo entiende instalación y uso con README y como máximo 3 guías; el historial interno no está mezclado.

## Orden recomendado
`R6 → R7 → R8 → R9 → R10 → R11 → R12 → R13 → R14`

R6–R8 cubren seguridad, datos y API; R9–R11 deuda técnica; R12–R14 experiencia de usuario y documentación.
