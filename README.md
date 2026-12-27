# Descargador MP3/MP4

Este programa te permite descargar videos de YouTube en formato MP3 y MP4 desde tu propio entorno, evitando la publicidad abusiva y riesgos de seguridad que puedan tener los convertidores que se encuentran en internet. Este proyecto nació al no saber responder a un conocido si esos convertidores en internet son seguros, y aunque hoy en día no se usen mucho, si es que es mejor tenerlo para evitar cualquier problema de seguridad.

Está desarrollado en **Python** y empaquetado con **Docker** para una instalación sencilla.
Guías principales: [configuración](doc/configuracion.md), [arquitectura](doc/arquitectura.md),
[flujo de datos](doc/flujo-de-datos.md) y [índice completo](doc/INDICE.md).

---

## Funcionalidades

- ✅ Descarga de vídeos de YouTube en formato **MP3** y **MP4**
- ✅ **Bot de Telegram** para descargas desde el móvil
- ✅ **Sistema de colas** con notificaciones de progreso
- ✅ **Cover art** automático (thumbnail del vídeo como imagen del álbum)
- ✅ **Control de acceso** para el bot de Telegram (solo usuarios autorizados)
- ✅ **Panel de administración** (/admin) para gestionar usuarios
- ✅ **Limpieza automática** de archivos después de 2 horas
- ✅ **Logs** con retención de 7 días

---

## Requisitos

- Docker y Docker Compose instalados
- Token de bot de Telegram (opcional, solo si usas el bot)
- ID de administrador de Telegram (requerido para usar /admin)

---

## Instalación

### 1. Clonar el repositorio

```bash
git clone https://github.com/Ignaciogovo/descargador_mp3.git
cd descargador_mp3
```

### 2. Configurar variables de entorno

El `docker-compose.yml` de la raíz monta el `.env` del proyecto como
`/app/.env`. Para preparar la configuración:

```bash
cp .env.example .env
```

Edita `.env` según lo que necesites. Para usar solo la web:

```
MODO=web
CONTROL_ACCESO=N
```

Si usas Telegram, añade tu token y tu ID como administrador:

```
TELEGRAM_BOT_TOKEN=tu_token_aqui
TELEGRAM_ADMIN_ID=tu_id_aqui
```

### 3. Obtener tu ID de Telegram

Habla con [@userinfobot](https://t.me/userinfobot) en Telegram para obtener tu ID.

### 4. Construir y ejecutar

```bash
docker compose up -d
```

Compose construye la imagen localmente (`pull_policy: build`), sin intentar
descargarla de ningún registry, y la etiqueta como `descargador_mp3:latest`.
El mismo comando sirve para arrancar y para actualizar: reconstruye la imagen
con los cambios y recrea el contenedor si es necesario. Comprueba que está
arrancado:

```bash
docker compose ps
```

---

## Uso

### Web

Accede a http://127.0.0.1:5000 desde tu navegador:

1. Introduce una URL de YouTube
2. Selecciona el formato (MP3 o MP4)
3. Pulsa "Procesar"
4. Espera a que termine la descarga
5. Pulsa el botón de descarga

### Telegram

1. Busca tu bot en Telegram
2. Envía `/start`
3. Envía una URL de YouTube
4. Selecciona MP3 o MP4
5. Recibe el archivo cuando termine

### Comandos de Administrador

El administrador puede gestionar usuarios autorizados con los siguientes comandos:

| Comando | Descripción |
|---------|-------------|
| `/admin add <id> <nombre>` | Añadir usuario autorizado |
| `/admin remove <id>` | Eliminar usuario autorizado |
| `/admin list` | Listar usuarios autorizados |
| `/admin help` | Mostrar ayuda |

**Ejemplos:**
```
/admin add 123456789 Ignacio
/admin remove 123456789
/admin list
```

**Nota:** Solo el administrador (configurado en `TELEGRAM_ADMIN_ID`) puede usar estos comandos.

---

## Configuración

La configuración vive en el `.env` de la raíz del proyecto (plantilla en
`.env.example`). Variables principales:

- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ADMIN_ID`
- `CONTROL_ACCESO` (`S`/`N`), `MODO` (`web`, `telegram`, `ambos`)
- `MAX_COLA_DESCARGAS` (límite por proceso; en `MODO=ambos` el total es `2 ×`)

Edita `MODO` en ese `.env` y reinicia con `docker compose restart`.
La lista de usuarios autorizados está en `app/config/usuarios_autorizados.txt`
(formato `id|nombre`).

La versión se define en `VERSION`, se muestra al arrancar en los logs
(`[MAIN] Versión X.Y.Z`) y el histórico de cambios está en
[CHANGELOG.md](CHANGELOG.md).

Detalle completo en [doc/configuracion.md](doc/configuracion.md).

---

## Logs

Los archivos de log se encuentran en `app/logs` en el proyecto (`/app/logs` dentro del contenedor):

| Archivo | Descripción |
|---------|-------------|
| `access.log` | Intentos de acceso al bot y comandos de administración |
| `cola_descargas_flask.log` | Actividad de la cola del proceso web |
| `cola_descargas_telegram.log` | Actividad de la cola del proceso de Telegram |

Todos los logs rotan cada medianoche y se conservan 7 días. La cola usa un
archivo por proceso porque los dos escriben a la vez y rotar el mismo archivo
desde dos procesos pierde líneas.

---

## Mantenimiento

### Actualizar o volver a una versión

Para actualizar:

```bash
git pull
docker compose up -d
```

Para volver a una versión anterior:

```bash
git fetch --tags
git checkout v1.3.0          # o la versión deseada
docker compose up -d
```

Compose reconstruye la imagen localmente con el código actualizado y recrea el
contenedor. Cada release está etiquetada en Git (`vX.Y.Z`); los cambios de cada
versión están en [CHANGELOG.md](CHANGELOG.md). No reutilices una etiqueta ya
publicada: si vuelves atrás, hazlo con `git checkout` sobre el tag.

### Ver logs en tiempo real

```bash
docker compose logs -f
```

Guías: [arquitectura](doc/arquitectura.md) · [configuración](doc/configuracion.md) · [flujo de datos](doc/flujo-de-datos.md) · [índice completo](doc/INDICE.md).

---

## ⚠️ Notas importantes

- Este proyecto es para fines educativos. Evita usarlo para actividades fraudulentas o ilegales.
- Los archivos se borran automáticamente después de 2 horas.
- La lista de usuarios autorizados (`app/config/usuarios_autorizados.txt`) es solo para el bot de Telegram.
- La interfaz web no utiliza este sistema de control de acceso.
- Asegúrate de tener Docker y Docker Compose instalados.

---

## Tecnologías

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) - Descarga de vídeos
- [FFmpeg](https://ffmpeg.org/) - Procesamiento de audio/vídeo
- [Flask](https://flask.palletsprojects.com/) - Interfaz web
- [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) - Bot de Telegram
- [Docker](https://www.docker.com/) - Contenedor

---

## Imagen de la aplicación

![Imagen de la web](https://github.com/Ignaciogovo/descargador_mp3/blob/master/varios/imagenes/index.png)
