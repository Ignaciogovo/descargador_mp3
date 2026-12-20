# Configuración

Este documento explica cómo configurar el proyecto para ejecutarlo.

---

## Variables de Entorno

El proyecto usa variables de entorno para la configuración. Se pueden definir en un archivo `.env` o directamente en Docker.

### Variables disponibles

| Variable | Descripción | Valor por defecto | Obligatoria |
|----------|-------------|-------------------|-------------|
| `MODO` | Qué servicios iniciar | `ambos` | No |
| `TELEGRAM_BOT_TOKEN` | Token del bot de Telegram | - | Solo si usas Telegram |
| `TELEGRAM_ADMIN_ID` | ID de Telegram del administrador (`/admin`) | - | Para usar `/admin` |
| `CONTROL_ACCESO` | `S` activa la lista de usuarios autorizados; `N` la desactiva | `N` | No |
| `MAX_COLA_DESCARGAS` | Máx. solicitudes activas por proceso (en cola + en proceso). En `MODO=ambos` el límite efectivo es `2 × MAX_COLA_DESCARGAS` | `50` | No |

### Valores de MODO

```bash
# Solo web
MODO=web

# Solo Telegram
MODO=telegram

# Ambos (web + Telegram)
MODO=ambos
```

---

## Archivo .env

Crea un archivo `.env` en la carpeta `app` si ejecutas sin Docker (el ejemplo
está en `app/config/.env.example`). Con el `docker-compose.yml` actual, el
contenedor monta `${HOME}/.secrets/bot_telegram_mp3/.env` como `/app/.env` en
solo lectura, así que edita ese archivo o cambia la ruta en el volumen:

```bash
# Modo de ejecución: web, telegram o ambos
MODO=ambos

# Token del bot de Telegram (opcional)
# Para obtenerlo: busca @BotFather en Telegram
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz

# Control de acceso del bot (S/N) y administrador
CONTROL_ACCESO=N
TELEGRAM_ADMIN_ID=123456789

# Máximo de descargas en cola (opcional)
MAX_COLA_DESCARGAS=50
```

La lista de usuarios autorizados, si `CONTROL_ACCESO=S`, vive en
`app/config/usuarios_autorizados.txt` con formato `id|nombre`.

---

## Ejecución con Docker

### Estructura de archivos

```
descargador_mp3/
└── app/
    ├── app.py
    ├── gestion_download.py
    ├── cola_descargas.py
    ├── telegram_bot.py
    ├── acceso.py
    ├── admin.py
    ├── rutas.py
    ├── urls.py
    ├── start.py
    ├── templates/
    │   └── index.html
    ├── Dockerfile
    ├── docker-compose.yml
    ├── .env                # Configuración local (o montada desde secrets)
    ├── config/
    │   ├── .env.example
    │   └── usuarios_autorizados.txt
    └── downloads/          # Se crea automáticamente
```

### docker-compose.yml

El archivo real está en `app/docker-compose.yml` (se ejecuta desde `app/`):

```yaml
services:
  downloader_mp3-flask:
    container_name: downloader_mp3
    build: .
    ports:
      - "5000:5000"
    volumes:
      - .:/app
      - ./logs:/app/logs
      - ${HOME}/.secrets/bot_telegram_mp3/.env:/app/.env:ro
```

`MODO`, `TELEGRAM_BOT_TOKEN`, `CONTROL_ACCESO`, `TELEGRAM_ADMIN_ID` y
`MAX_COLA_DESCARGAS` se leen desde el `.env` montado en `/app/.env`.
Compose ya no declara `version` ni variables `FLASK_APP`/`FLASK_ENV`.

El contenedor se ejecuta como root (pendiente de mejora); `start.py` se
lanza directamente con `CMD ["python", "start.py"]`.

### Comandos Docker

```bash
# Construir la imagen
docker-compose build

# Iniciar el contenedor
docker-compose up

# Iniciar en segundo plano
docker-compose up -d

# Ver logs
docker-compose logs -f

# Detener
docker-compose down

# Reiniciar
docker-compose restart
```

El `Dockerfile` instala `yt-dlp[default,deno]` sin versión fijada: en cada
reconstrucción completa (`docker-compose build --no-cache`) se descarga la
última versión estable disponible en PyPI.

---

## Ejecución sin Docker (desarrollo local)

### Requisitos

```bash
# Python 3.12 (versión usada en el Dockerfile; 3.9+ debería funcionar)
python3 --version

# Instalar FFmpeg del sistema (yt-dlp lo busca en PATH)
sudo apt update && sudo apt install ffmpeg

# Instalar dependencias Python (yt-dlp con runtime JS deno incluido)
pip install flask 'yt-dlp[default,deno]' python-telegram-bot==20.8 python-dotenv nest-asyncio
```

### Estructura de archivos

```
descargador_mp3/
└── app/
    ├── app.py
    ├── gestion_download.py
    ├── cola_descargas.py
    ├── telegram_bot.py
    ├── acceso.py
    ├── admin.py
    ├── rutas.py
    ├── urls.py
    ├── start.py
    ├── templates/
    │   └── index.html
    ├── .env                # Tus configuraciones
    └── downloads/          # Se crea automáticamente al descargar
```

### Ejecutar

```bash
cd app
python start.py
```

O si prefieres solo el servidor web:

```bash
cd app
python -c "from app import app; app.run(host='0.0.0.0', port=5000)"
```

---

## Puertos y URLs

| Servicio | URL |
|----------|-----|
| Web | http://localhost:5000 |
| Telegram | @tu_bot_en_telegram |

---

## Configuración Avanzada

### Cambiar la carpeta de descargas

La carpeta se define una sola vez en `app/rutas.py` (`DOWNLOADS_DIR`);
`app.py`, `gestion_download.py` y el resto de módulos la usan desde ahí.
Cambia `DOWNLOADS_DIR` en `rutas.py` si necesitas otra ubicación.

### Cambiar la calidad del MP3

Edita `gestion_download.py`:

```python
'preferredquality': '192',  # 128, 192, 256, 320
```

### Aumentar el tamaño máximo de la cola

Edita `.env`:

```bash
MAX_COLA_DESCARGAS=100
```

En `MODO=ambos` cada proceso (web y Telegram) tiene su propia cola, por lo
que el límite efectivo es el doble del valor configurado.

---

## Solución de problemas

### Error: "TELEGRAM_BOT_TOKEN no configurado"

El token de Telegram no está definido.

**Solución:** 
1. Obtén un token de @BotFather
2. Añádelo al archivo `.env`:
   ```bash
   TELEGRAM_BOT_TOKEN=tu_token
   ```
3. Reinicia el contenedor

### Error: "No se pudo conectar a YouTube" o "HTTP Error 403"

Problemas de red o YouTube bloqueando la conexión.

**Solución:**
- Verificar conexión a internet
- Puede que YouTube esté bloqueando la IP
- Si el 403 es al descargar el audio, `download_mp3()` reintenta con los
  clientes `visionos` y `tv_samsung`; si persiste, puede ser un bloqueo de IP

### Error: "Archivo no encontrado"

El archivo se borró antes de poder descargarlo.

**Solución:**
- Los archivos se borran después de 2 horas
- Descarga el archivo inmediatamente después de que aparezca el botón

---

## Siguiente paso

Para ver términos técnicos, lee [Glosario](glosario.md).
