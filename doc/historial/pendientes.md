# Pendientes — Auditoría del proyecto

Estado: auditoría histórica. Los puntos 1–15 quedaron resueltos en las rondas
1–5 de `doc/historial/rondas.md` (el texto original se conserva como referencia).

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

---

## Nuevos pendientes — auditoría posterior (reorganización y limpieza)

Contexto: auditoría estática completa del repo actual (61 tests OK en el
entorno de validación). Carga asumida: un contenedor Docker doméstico, pocos
usuarios de confianza, procesos Flask y Telegram separados, un worker por
proceso y descargas secuenciales.

### Must fix

#### 16. `.dockerignore` ausente: la imagen incluye secretos y datos locales
`app/Dockerfile:10`

- **Qué es:** `COPY . /app` copia todo el contexto de construcción; Docker no lee `.gitignore`.
- **Problema:** `app/config/usuarios_autorizados.txt` (IDs reales de Telegram), `app/downloads/*.mp3`, `app/logs/*` y `app/.env` pueden acabar en capas de la imagen y filtrarse al compartir/publicar la imagen.
- **Fix:** crear `app/.dockerignore` con `.env`, `downloads/`, `logs/`, `__pycache__/`, `*.pyc`, `.pytest_cache/` y `config/usuarios_autorizados.txt` (mantener los `.example`).
- **Si no se hace:** datos personales y descargas locales viajan dentro de cada imagen.

#### 17. Archivo de usuarios no atómico y nombres con `|` corruptos
`app/acceso.py:114-120, 311, 335-365`

- **Qué es:** el parser separa por `|`, la limpieza de nombres no rechaza `|` y `eliminar_usuario()` reescribe con `open(..., "w")`.
- **Problema:** `/admin add 123456789 A|B` guarda `123456789|A|B`, se lee como `A` y al eliminar se reescribe `123456789|A` perdiendo `B`; un fallo durante la reescritura puede truncar el archivo y bloquear a todos.
- **Fix:** usar `split("|", 1)`, validar/rechazar `|` en nombres y reescribir con archivo temporal + `os.replace()` preservando comentarios y líneas no afectadas.
- **Si no se hace:** una acción de admin o un corte puede corromper la lista de acceso.

#### 18. La limpieza puede borrar una descarga activa
`app/gestion_download.py:13-32`

- **Qué es:** `borrar_archivos()` elimina cualquier archivo con `getctime()` mayor de 2 horas.
- **Problema:** una descarga lenta de más de 2 horas deja un `.part` antiguo que la limpieza borra mientras yt-dlp escribe; además `ctime` cambia con metadatos.
- **Fix:** ignorar `.part` y temporales, borrar solo extensiones finales de medios y usar una lista compartida de archivos activos si hace falta.
- **Si no se hace:** descargas largas pueden fallar o perder datos.

#### 19. Web publicada en todas las interfaces sin autenticación
`app/docker-compose.yml:5-6`, `app/app.py:76-153`

- **Qué es:** Compose publica `5000:5000` en todas las interfaces; `/` acepta cualquier URL de YouTube y encola descargas; el control de acceso solo existe en Telegram.
- **Problema:** en un VPS con el puerto abierto, cualquier visitante o bot llena la cola de 50 elementos por proceso y el disco con archivos de 2 horas de retención.
- **Fix:** publicar por defecto en `127.0.0.1:5000:5000` y documentar proxy inverso con auth para acceso remoto; opcionalmente token web.
- **Si no se hace:** servidores expuestos quedan vulnerables a abuso de disco/CPU.

### Should fix

#### 20. Dos peticiones del mismo usuario Telegram se pisan en la cola
`app/cola_descargas.py:38-67, 115-116`

- **Qué es:** `self.solicitudes` está indexado solo por `user_id`; `obtener_posicion()` revisa primero la cola y luego el diccionario.
- **Problema:** si un usuario envía dos URLs antes de terminar la primera, la segunda sobrescribe `solicitudes[user_id]`; ambas siguen en cola y la posición/limpieza quedan inconsistentes.
- **Fix:** usar un id interno único por solicitud (`user_id:uuid`) como clave de diccionario/cola, manteniendo `user_id` solo para notificaciones; o rechazar una segunda solicitud activa del mismo usuario.
- **Si no se hace:** el estado de la cola para usuarios activos es confuso y la limpieza frágil.

#### 21. Errores no-AJAX perdidos y códigos HTTP inconsistentes
`app/app.py:78, 109-124`

- **Qué es:** `formulario()` construye `mensaje` para POST normales pero siempre renderiza `index.html` sin usarlo; cola llena en AJAX devuelve HTTP 200.
- **Problema:** un POST normal con cola llena devuelve una página 200 vacía sin error; un formato inválido devuelve texto 400; los clientes AJAX no distinguen por status.
- **Fix:** devolver 400 también para cola llena y mostrar el mensaje en la plantilla o eliminar las ramas no-AJAX y responder texto claro.
- **Si no se hace:** usuarios sin JavaScript no ven el fallo y los clientes necesitan parsear el cuerpo.

#### 22. Build Docker lento y dependencias no reproducibles
`app/Dockerfile:10-12`

- **Qué es:** `COPY . /app` va antes de `pip install` y las dependencias (incluido `yt-dlp`) no están fijadas.
- **Problema:** cada cambio de código invalida la capa e reinstala todo; una nueva release de `yt-dlp` puede cambiar el comportamiento sin cambio en el repo.
- **Fix:** crear `app/requirements.txt` con versiones fijadas (o versión explícita de `yt-dlp` con proceso de actualización), copiarlo antes del código y después `COPY . /app`.
- **Si no se hace:** builds lentos, no reproducibles y roturas por actualización externa.

#### 23. Logger duplicado y rotación concurrente del mismo archivo
`app/acceso.py:33-75`, `app/cola_logs.py:8-58`

- **Qué es:** dos implementaciones del logger con rotación y fallback a `/tmp`; Flask y Telegram escriben `cola_descargas.log` desde procesos distintos.
- **Problema:** a medianoche ambos procesos pueden rotar el mismo archivo y perderse o mezclarse líneas; los cambios en un logger no se reflejan en el otro.
- **Fix:** un único helper de configuración de logging; usar archivos separados por proceso o una rotación segura entre procesos.
- **Si no se hace:** logs poco fiables y código duplicado que divergirá.

#### 24. Reintento 403 frágil ante cambios de yt-dlp
`app/gestion_download.py:54-55, 130-133`

- **Qué es:** solo reintenta si el texto contiene exactamente `"HTTP Error 403"` y usa clientes fijos `visionos`/`tv_samsung`.
- **Problema:** si yt-dlp cambia el mensaje o envuelve el error, no hay reintento; si YouTube cambia los clientes, el fallback deja de funcionar. Los tests simulan solo ese texto exacto.
- **Fix:** inspeccionar el estado HTTP de la excepción cuando exista (manteniendo el texto como fallback), centralizar los clientes en una constante y probar un error envuelto.
- **Si no se hace:** el fallo conocido vuelve tras una actualización de dependencia.

#### 25. Documentación solapada e historial interno mezclado con guías
`README.md:15-157`, `doc/INDICE.md:5-13`, `doc/rondas.md:1-575`, `doc/pendientes.md:1-159`

- **Qué es:** 12 archivos Markdown (~3.460 líneas) repiten instalación, configuración, arquitectura y flujos; `rondas.md` y `pendientes.md` son historial interno.
- **Problema:** un usuario nuevo ve la misma tabla de variables en README y `doc/configuracion.md`, y `doc/historial/rondas.md` tiene 575 líneas de trabajo ya terminado; el historial antiguo aún habla de 7 tests/Flask ausente.
- **Fix:** dejar README como quickstart único; conservar pocas guías (configuración, arquitectura, desarrollo/tests); mover o borrar `doc/historial/rondas.md`, `doc/pendientes.md` y las tablas duplicadas.
- **Si no se hace:** los nuevos colaboradores deben leer historial interno y documentación duplicada.

#### 26. Módulos con responsabilidades mezcladas
`app/acceso.py:1-410`, `app/gestion_download.py:13-138`, `app/telegram_bot.py:26-199`

- **Qué es:** `acceso.py` mezcla almacenamiento de usuarios, decorador y logging; `gestion_download.py` mezcla descarga, limpieza y renombrado; `telegram_bot.py` mezcla handlers y envío de callbacks.
- **Problema:** cambiar una regla de limpieza obliga a leer autenticación; el sender de Telegram y los comandos comparten archivo; ya hay logger duplicado y tests que parchean muchos globals.
- **Fix:** reorganizar por responsabilidades ya existentes sin añadir capas: utilidades de archivo/limpieza, un helper de logging y separar handlers de Telegram del sender de callbacks.
- **Si no se hace:** el código sigue siendo difícil de entender y los cambios cruzan módulos no relacionados.

### Nice to have

#### 27. Código muerto, imports y bloque manual
`app/cola_descargas.py:15-19, 53-54`, `app/acceso.py:8`, `app/telegram_bot.py:137`, `app/gestion_download.py:145-148`

- **Qué es:** `SolicitudDescarga.callback` y el parámetro `callback=` de `agregar()` no se leen en ningún sitio; `datetime`/`timedelta` no se usan; `handle_message()` asigna `user_id` sin usarlo; el `__main__` de `gestion_download.py` tiene una URL fija.
- **Problema:** `grep` confirma que son APIs muertas; parecen soportar callbacks que en realidad se ignoran.
- **Fix:** borrar campo/parámetro, imports y variables sin uso, y el bloque manual con URL hardcodeada.
- **Si no se hace:** ruido y riesgo de que alguien use un callback inexistente.

#### 28. Recursos de terceros en la interfaz web
`app/templates/index.html:7-8, 197`

- **Qué es:** la página carga Google Fonts, NES.css desde unpkg y un GIF de gifer; además declara `lang="en"` con UI en español.
- **Problema:** sin internet se pierden estilos/imagen y cada visita expone metadatos a terceros.
- **Fix:** servir CSS/recursos locales (o quitar GIF/fuente) y cambiar a `lang="es"`.
- **Si no se hace:** la interfaz depende de CDNs externos y falla offline.

#### 29. Tests con stubs duplicados y rama de callback sin cubrir
`tests/test_admin.py:1-40`, `tests/test_acceso.py:1-40`, `tests/test_telegram_callback.py:1-100`, `app/telegram_bot.py:172-179`

- **Qué es:** varios archivos repiten setup de stubs; los tests de callback cubren el camino feliz pero no datos inválidos.
- **Problema:** un callback Telegram con `data="mp3|bad"` o sin `|` no tiene test de rechazo; un refactor podría aceptar ids inválidos o romper sin test.
- **Fix:** centralizar stubs en un helper de tests y añadir un test para formato/id inválido y otro para rechazo de URL no YouTube en `handle_message()`.
- **Si no se hace:** tests ruidosos y regresiones de validación sin detectar.

#### 30. `/estado_descarga` expone ruta absoluta del servidor
`app/app.py:144-145`

- **Qué es:** el estado devuelve `archivo=/descargar?archivo=%2Fapp%2Fdownloads%2F...`.
- **Problema:** el cliente ve `/app/downloads/...`; no es necesario porque `ruta_descarga_segura()` resuelve rutas relativas.
- **Fix:** devolver solo el nombre de archivo o ruta relativa `downloads/...` y mantener la ruta absoluta solo en el estado interno.
- **Si no se hace:** pequeña fuga de información y API acoplada a rutas de despliegue.
