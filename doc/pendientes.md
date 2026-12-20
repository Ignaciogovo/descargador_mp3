# Pendientes — Auditoría del proyecto

Estado: auditoría histórica. Los puntos 1–15 quedaron resueltos en las rondas
1–5 de `doc/rondas.md` (el texto original se conserva como referencia).

**Estado actual (rondas 1–5):** 61 tests OK; sin `/app` literales en el código;
`start.sh` y `app/tests/` eliminados; build Docker y pruebas reales de
YouTube/Telegram quedan como validación manual pendiente.

**Qué hace este repo:** aplicación Flask + bot de Telegram que descarga audio (MP3) o vídeo (MP4) de YouTube con yt-dlp. Usa una cola en memoria con un worker por proceso, un panel `/admin` para autorizar usuarios de Telegram y borra descargas a las 2 horas.

**Carga asumida:** un contenedor Docker, uso doméstico con pocos usuarios, descargas secuenciales. No está pensada para muchos usuarios concurrentes ni para varias instancias.

**Cómo está montado hoy:** `app/start.py` lanza dos procesos (Flask y Telegram) y un hilo de limpieza; el `.env` se monta en solo lectura desde `~/.secrets`; logs en `/app/logs`; tests en `tests/`; `app/tests/` está ignorado por Git.

---

## Must fix

### 1. La ejecución local documentada no arranca y hay rutas `/app` fijas
`app/start.py:9` · `app/acceso.py:14-17` · `app/cola_logs.py:9` · `app/gestion_download.py:22` · `app/app.py:15-17`

- **Qué es:** `start.py` hace `os.chdir('/app')` sin condición. `acceso.py` escribe usuarios en `/app/config` y logs en `/app/logs`; `cola_logs.py` usa `/app/logs` por defecto; `borrar_archivos()` usa `downloads` relativo, mientras `app.py` calcula una ruta absoluta basada en `__file__`.
- **Problema:** el `README` y `doc/configuracion.md` dicen que se puede ejecutar en local con `cd app && python start.py`. En una máquina sin `/app` falla con `FileNotFoundError`. Si `/app` existe, el bot escribe la lista de usuarios en otro sitio que el repo. Y si `/app/logs` no se puede crear, `acceso._obtener_logger()` lanza `FileNotFoundError` al primer intento bloqueado o comando `/admin`: el bot no responde.
- **Fix:** definir una base única (`Path(__file__).resolve().parent`) y usarla en `acceso.py`, `cola_logs.py`, `gestion_download.py` y `app.py`; en `start.py` cambiar a `os.chdir(Path(__file__).resolve().parent)`. Añadir fallback a `/tmp` en el logger de `acceso` como ya hace `cola_logs`.
- **Si no se hace:** el modo local documentado sigue roto, y el control de acceso puede fallar justo cuando intenta registrar o rechazar a alguien.

### 2. El bot de Telegram acepta cualquier URL; la web solo acepta YouTube
`app/telegram_bot.py:22-27,129-161,186-191` · `app/app.py:22-31,95-99`

- **Qué es:** la web valida con `es_url_youtube()`. Telegram usa un regex que acepta cualquier dominio (`https?://...\.[...]`). Si no extrae `video_id`, los botones usan `mp3|None` y la URL original se guarda en `url_cache`; al pulsar, se descarga esa URL con yt-dlp.
- **Problema:** caso concreto: un usuario autorizado (o cualquiera si `CONTROL_ACCESO=N`) envía `https://example.com/algo`, el bot la acepta y el servidor la descarga. Es una inconsistencia entre canales y una superficie de SSRF/descarga arbitraria en el servidor. Además, el regex acepta URLs que no son de YouTube aunque el mensaje diga "URL de YouTube".
- **Fix:** reutilizar `es_url_youtube` (y la extracción del id) en el bot. Mover esas dos funciones a un módulo pequeño compartido (p. ej. `urls.py`) o importarlas de `app.py` sin arrastrar Flask; sustituir `URL_PATTERN` y `YOUTUBE_VIDEO_PATTERN` por esa validación. Actualizar tests.
- **Si no se hace:** el bot sigue descargando dominios no previstos y los dos canales aplican reglas distintas.

### 3. Con `MODO=ambos` hay dos colas y dos workers, no una
`app/start.py:46-56` · `app/cola_descargas.py:146` · `app/gestion_download.py:42-51`

- **Qué es:** Flask y Telegram son procesos separados; cada uno importa su propio singleton `cola_descargas` con su worker y su `MAX_COLA`. La documentación (`doc/arquitectura.md`) dice que hay un solo worker y un límite global.
- **Problema:** caso concreto: la misma canción se pide desde web y desde Telegram a la vez. Ambos workers escriben `downloads/<titulo>.mp3` y llaman a `renombrar_archivo()`; uno puede renombrar o borrar el archivo que el otro está escribiendo, y una descarga devuelve `Error:` aunque el archivo exista. El límite real también es `2 × MAX_COLA_DESCARGAS`.
- **Fix:** decidir y documentar. La opción pequeña: aceptar "una cola por servicio" y corregir docs/README; añadir además `%(id)s` al `outtmpl` (o subcarpeta por solicitud) para evitar colisiones de nombre. Si se quiere de verdad una cola única, tendría que vivir en un solo proceso y el otro pedirle trabajo (HTTP o similar), que es un cambio mayor.
- **Si no se hace:** descargas simultáneas del mismo título pueden fallar de forma intermitente y el límite de cola no es el que anuncia la configuración.

---

## Should fix

### 4. `@requiere_autorizacion` falla con `CallbackQuery` y `handle_callback` lo duplica a mano
`app/acceso.py:247-269` · `app/telegram_bot.py:164-180`

- **Qué es:** el decorador comprueba `hasattr(update, "message")`. En python-telegram-bot, `Update.message` existe siempre con valor `None` cuando el update es un botón; `hasattr` devuelve `True` y `update.message.text` lanza `AttributeError`.
- **Problema:** hoy no explota porque `handle_callback` no usa el decorador y repite a mano la autorización, el registro y el mensaje de rechazo. Si alguien aplica el decorador a un `CallbackQueryHandler` como indica su docstring, el handler revienta con `CONTROL_ACCESO=S`.
- **Fix:** usar `if update.message is not None:` / `elif update.callback_query is not None:`; aplicar `@requiere_autorizacion` a `handle_callback` y borrar las líneas duplicadas (~20). Añadir un test del decorador con ambos tipos de update.
- **Si no se hace:** queda un fallo latente y dos copias de la misma regla de autorización que pueden divergir.

### 5. El callback de Telegram ejecuta `asyncio.run` desde el hilo worker y bloquea la cola al subir el archivo
`app/telegram_bot.py:48-105` · `app/cola_descargas.py:112-116`

- **Qué es:** el worker llama al callback síncrono, que hace `asyncio.run(enviar_mensaje_async())` y dentro usa `context.bot` (creado en el loop principal del bot). Además el envío del archivo (hasta 50 MB) ocurre antes de que el worker marque `procesando=False`.
- **Problema:** dos casos: (a) mientras Telegram sube un archivo, la siguiente descarga de la cola no empieza; (b) usar un bot/`httpx` del loop principal desde un loop nuevo en otro hilo es frágil; si falla, el error solo se imprime y el usuario nunca recibe el archivo ni aviso. No hay test de este camino.
- **Fix:** guardar el loop del bot al arrancar y usar `asyncio.run_coroutine_threadsafe(...)` desde el worker; o hacer que el worker solo notifique y que el envío se programe como tarea en el loop del bot. Liberar la cola antes de subir el archivo.
- **Si no se hace:** descargas en serie más lentas de lo necesario y riesgo de perder notificaciones/archivos sin traza clara.

### 6. `start.py` solo vigila el primer proceso
`app/start.py:64-70`

- **Qué es:** `procesos[0].join()` espera solo al proceso Flask. Nada revisa si el proceso de Telegram sigue vivo.
- **Problema:** caso concreto: `MODO=ambos` con `TELEGRAM_BOT_TOKEN` inválido o ausente. `iniciar_bot()` termina, el proceso muere, Flask sigue levantado y el contenedor parece sano, pero el bot no existe. No hay log de error del padre ni reinicio.
- **Fix:** esperar en bucle comprobando `p.is_alive()` de todos los procesos; si alguno muere, imprimir qué servicio cayó y terminar (o reiniciarlo). Son ~6 líneas.
- **Si no se hace:** fallos del bot pasan desapercibidos hasta que un usuario se queja.

### 7. Diccionarios en memoria que crecen sin límite
`app/app.py:14,102` · `app/telegram_bot.py:43-44,147`

- **Qué es:** `estados_descarga` guarda una entrada por cada POST web y nunca la borra. `url_cache` guarda una entrada por cada URL recibida y solo la borra si el usuario pulsa un botón. `user_sessions` no se usa en ningún sitio.
- **Problema:** caso concreto: semanas de uso del bot y de la web → la RAM de ambos procesos crece sin techo. También las entradas completadas guardan rutas de archivos ya borrados a las 2 horas.
- **Fix:** purgar `estados_descarga` en el hilo de limpieza (o al consultar si la entrada es antigua) y limitar/caducar `url_cache` (por ejemplo, purgar entradas de más de unos minutos en el mismo hilo); borrar `user_sessions`.
- **Si no se hace:** fuga lenta de memoria, invisible hasta que el contenedor lleva mucho tiempo levantado.

### 8. Sin tests de acceso/autorización; el único test de admin está ignorado por Git
`tests/` · `app/tests/test_admin_full.py:13` · `.gitignore` (`app/tests/`)

- **Qué es:** los tests versionados cubren cola, reintento 403 y validación web. `acceso.py` (autorización, alta/baja de usuarios, decorador) y los handlers de Telegram no tienen tests en `tests/`. El test de admin que existe está en `app/tests/`, que `.gitignore` excluye, tiene la ruta fija `/workspace/descargador_mp3/app` y no lo descubre `python -m unittest discover -s tests`.
- **Problema:** un cambio en `acceso.py` o en `admin.py` puede romper la autorización o la gestión de usuarios sin que salte ningún test; nadie más que tú ejecuta ese archivo.
- **Fix:** añadir 2–3 tests pequeños en `tests/test_acceso.py` usando `tempfile` y parcheando `ARCHIVO_USUARIOS`/`ARCHIVO_LOG`/`CARPETA_LOGS`: alta y baja, `es_admin`, decorador con mensaje y callback. Borrar `app/tests/` o moverlo a `tests/` corregido.
- **Si no se hace:** la parte con más lógica de permisos sigue sin red de seguridad.

### 9. Configuración Docker y `.env` con duplicados y restos obsoletos
`app/docker-compose.yml:1-15` · `app/.env.example` · `app/config/.env.example` · `app/Dockerfile:2`

- **Qué es:** Compose declara `version: '3.8'` (obsoleto en Compose v2) y variables `FLASK_APP`/`FLASK_ENV` que `start.py` no usa (Flask ignora `FLASK_ENV` desde 2.3). Existen dos `.env.example` distintos: `app/.env.example` no incluye `CONTROL_ACCESO` ni `TELEGRAM_ADMIN_ID`; el bueno es `app/config/.env.example`. El Dockerfile usa `MAINTAINER` (deprecado).
- **Problema:** un desarrollador nuevo puede copiar el `.env.example` equivocado y quedarse sin control de acceso ni admin; el compose muestra avisos y variables que no hacen nada.
- **Fix:** en `docker-compose.yml` quitar `version` y el bloque `environment`; borrar `app/.env.example` y dejar solo `app/config/.env.example` como fuente única (o actualizarlo y borrar el otro); sustituir `MAINTAINER` por `LABEL`. Opcional: añadir `restart: unless-stopped`.
- **Si no se hace:** configuración confusa y dos plantillas que se contradicen.

### 10. FFmpeg instalado dos veces y dependencia pesada de más
`app/Dockerfile:5-7,13` · `app/gestion_download.py:2,12,66`

- **Qué es:** el Dockerfile instala `ffmpeg` con `apt` y además `imageio[ffmpeg]` con `pip`. `gestion_download.py` usa `get_ffmpeg_exe()`, que devuelve el binario empaquetado por `imageio-ffmpeg`, así que el `ffmpeg` del sistema no se usa. `imageio[ffmpeg]` arrastra `numpy`, `pillow` y `imageio`.
- **Problema:** imagen Docker más grande de lo necesario, dos copias del mismo binario y una dependencia que hay que simular en los tests (`tests/test_cola_descargas.py`, `tests/test_gestion_download.py`). Además hace que importar `gestion_download` falle si `imageio_ffmpeg` no está instalado, aunque el sistema tenga `ffmpeg`.
- **Fix:** quedarse con el `ffmpeg` de `apt` y usar `'ffmpeg_location': 'ffmpeg'` (o quitar la opción y dejar que yt-dlp lo encuentre en `PATH`); eliminar `imageio[ffmpeg]` del Dockerfile, docs y stubs de tests. Alternativa al revés: quitar `apt ffmpeg` y quedarse solo con `imageio[ffmpeg]`.
- **Si no se hace:** se mantiene una dependencia y un binario duplicados que nadie pidió.

### 11. Código muerto en la web y estados que nunca se muestran
`app/app.py:1-8,52-78,125` · `app/templates/index.html:154-160`

- **Qué es:** `estado_callback_web` maneja `en_cola`, `avance_cola` y `descargando`, pero la cola solo emite `avance_cola` y `completado`. En `/estado_descarga`, el estado guardado se sobrescribe calculando la posición real: `avance_cola` nunca llega al navegador y la rama JS de `avance_cola` es inalcanzable. `render_template('index.html', mensaje=..., posicion_cola=..., session_id=...)` pasa variables que la plantilla no usa. Importa `render_template_string`, `threading` y `borrar_archivos` sin usarlos.
- **Problema:** la mitad de la máquina de estados de la web es decorativa; engaña al que la lea y ocupa código que hay que mantener.
- **Fix:** dejar en `estado_callback_web` solo el caso `completado` (éxito/error) y que `/estado_descarga` derive `en_cola`/`descargando`/`completado` de la cola y del dict; quitar ramas `en_cola`/`descargando` y la rama JS de `avance_cola`; borrar parámetros y imports sin uso. ~30 líneas menos.
- **Si no se hace:** no rompe nada, pero cualquiera que lea el código pensará que hay estados y mensajes que no existen.

### 12. Código muerto y duplicado en Telegram, admin, acceso y descarga
`app/telegram_bot.py:12,37-44,52-67,103,165,238-250` · `app/admin.py:5-10,13-26,139-143` · `app/acceso.py:195,396-403` · `app/gestion_download.py:45,50,152-168`

- **Qué es:**
  - `telegram_bot.py`: `normalizar_url` y `user_sessions` sin usar; imports sin usar (`es_admin`, `buscar_nombre_por_id`); import repetido dentro de `handle_callback`; ramas `en_cola` y `descargando` del callback (la cola no las emite); `TOKEN` comprobado dos veces (`main` e `iniciar_bot`).
  - `admin.py`: imports sin usar (`re`, `Optional`, `InlineKeyboard*`, `es_control_acceso_activo`); `user_display` calculado y no usado (líneas 139-143); `validar_user_id` repite las mismas comprobaciones que `acceso.anadir_usuario()`.
  - `acceso.py`: variable `user_display` en `registrar_intento_bloqueado` sin usar (línea 195); `obtener_ruta_config()` y `obtener_ruta_log()` sin llamadas; `eliminar_usuario` no valida longitud (Admin sí lo hace antes).
  - `gestion_download.py`: `re.sub(r'\|', ...)` está repetido porque el patrón exterior ya incluye `\|`; la línea 50 es un f-string que no hace nada; quedan 17 líneas en blanco al final.
  - `cola_descargas.esperar_resultado()` solo lo usan los tests; en producción no tiene llamadas.
- **Problema:** ~90 líneas de ruido que hay que leer, entender y mantener sin que aporten comportamiento.
- **Fix:** borrar cada bloque; dejar una sola validación de `user_id` (la de `acceso.py`, quitando la copia de `admin.py`); decidir si `esperar_resultado` se elimina junto con su test o se conserva documentado como API de pruebas.
- **Si no se hace:** el código parece más grande y más complejo de lo que realmente es.

---

## Nice to have

### 13. Posición de cola mostrada de forma distinta en web y Telegram
`app/templates/index.html:157-160` · `app/telegram_bot.py:203` · `app/app.py:133-142`

- **Qué es:** Telegram muestra `posicion + 1`; la web muestra `posicion` tal cual. La cola define `0` como "en proceso / primero".
- **Problema:** caso concreto: dos solicitudes, la primera descargando y la segunda esperando. El bot de Telegram dice "Posición: 2"; la web dice "Posición en cola: 1". Mismo estado, dos números.
- **Fix:** elegir uno ("número de solicitudes delante" o "puesto 1-based") y aplicarlo en `index.html` y `telegram_bot.py`; ajustar tests si toca.
- **Si no se hace:** confusión menor para el usuario, sin impacto técnico.

### 14. Contenedor ejecutado como root y wrapper `start.sh` innecesario
`app/Dockerfile` · `app/docker-compose.yml:8-9` · `app/start.sh:1-3`

- **Qué es:** el contenedor corre como root y escribe en el bind mount `.:/app` y `./logs`, dejando archivos de root en el host. `start.sh` solo ejecuta `python start.py`.
- **Problema:** permisos molestos en el host y un archivo de 3 líneas que añade una capa sin función.
- **Fix:** `USER` no-root con UID/GID configurables (opcional, requiere ajustar permisos de `downloads`, `logs` y config); cambiar `CMD ["./start.sh"]` por `CMD ["python", "start.py"]` y borrar `start.sh`.
- **Si no se hace:** funciona igual en un entorno doméstico; solo molesta al depurar o al borrar archivos desde el host.

### 15. Documentación y ejemplos con restos desactualizados
`AGENTS.md` · `app/config/usuarios_autorizados.txt.example:3` · `varios/Documetnacion_yt_dlp.txt`

- **Qué es:** `AGENTS.md` habla de `app/tests/test_gestion_download.py` (no existe), de `app/app.py` como único punto y de dependencias que ya no son las reales (faltan Telegram, dotenv, nest-asyncio). El ejemplo de usuarios tiene un comentario en ruso ("начинаются"). El archivo `Documetnacion_yt_dlp.txt` tiene el nombre mal escrito y no se referencia desde ningún sitio.
- **Problema:** documentación que miente a quien llegue nuevo; detalles que añaden ruido.
- **Fix:** actualizar `AGENTS.md` con la estructura real (`tests/`, dos procesos, dependencias actuales); corregir el comentario del ejemplo; renombrar o mover el archivo de documentación de yt-dlp a `doc/` o borrarlo si no se usa.
- **Si no se hace:** solo afecta a la experiencia de desarrollo, no al funcionamiento.

---

**Veredicto:** arreglar primero las rutas `/app` (1) y la validación de URLs en Telegram (2); después decidir qué hacer con la doble cola (3), el decorador roto (4) y los callbacks desde el hilo worker (5). Las simplificaciones (7, 9–12) son de bajo riesgo y buena parte del valor pedido.

**Lean:** ~-120 líneas, -1 dependencia (`imageio[ffmpeg]`), -1 `.env.example` duplicado, -1 script (`start.sh`).

**No comprobado (auditoría inicial):** no se ejecutó `docker-compose build/up` ni descargas reales de YouTube/Telegram; `python -m unittest discover -s tests` pasa 7 tests y falla solo `test_app.py` porque este entorno no tiene Flask instalado; `app/tests/test_admin_full.py` no se ejecutó (ruta fija a `/workspace` y fuera de Git); se leyeron README, `doc/configuracion.md`, `arquitectura.md` y `componentes-codigo.md` parcialmente, no el resto de `doc/`.
