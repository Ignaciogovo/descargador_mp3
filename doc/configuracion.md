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
| `MAX_COLA_DESCARGAS` | Máx. solicitudes activas (en cola + en proceso) | `50` | No |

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

Crea un archivo `.env` en la raíz del proyecto (o en la carpeta `app` si ejecutas sin Docker):

```bash
# Modo de ejecución: web, telegram o ambos
MODO=ambos

# Token del bot de Telegram (opcional)
# Para obtenerlo: busca @BotFather en Telegram
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz

# Máximo de descargas en cola (opcional)
MAX_COLA_DESCARGAS=50
```

---

## Ejecución con Docker

### Estructura de archivos

```
descargador_mp3/
├── app/
│   ├── app.py
│   ├── gestion_download.py
│   ├── cola_descargas.py
│   ├── telegram_bot.py
│   ├── start.py
│   ├── templates/
│   │   └── index.html
│   ├── Dockerfile
│   └── docker-compose.yml
├── .env                    # Tus configuraciones
└── downloads/              # Se crea automáticamente
```

### docker-compose.yml

```yaml
version: '3.8'

services:
  descargador:
    build: ./app
    container_name: descargador_mp3
    ports:
      - "5000:5000"
    volumes:
      - ./downloads:/app/downloads
      - ./.env:/app/.env
    environment:
      - MODO=ambos
      # - TELEGRAM_BOT_TOKEN=tu_token_aqui
    restart: unless-stopped
```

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

---

## Ejecución sin Docker (desarrollo local)

### Requisitos

```bash
# Python 3.9 o superior
python3 --version

# Instalar dependencias
pip install flask yt-dlp python-telegram-bot python-dotenv imageio[ffmpeg] nest_asyncio
```

### Estructura de archivos

```
descargador_mp3/
├── app/
│   ├── app.py
│   ├── gestion_download.py
│   ├── cola_descargas.py
│   ├── telegram_bot.py
│   ├── start.py
│   └── templates/
│       └── index.html
├── .env                    # Tus configuraciones
└── downloads/              # Debe existir
```

### Crear carpeta de descargas

```bash
mkdir -p downloads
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

Edita `gestion_download.py`:

```python
# En la función download_mp3()
yt_opts = {
    'outtmpl': 'tu_carpeta/%(title)s.%(ext)s',  # Cambia 'tu_carpeta'
}
```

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

### Error: "No se pudo conectar a YouTube"

Problemas de red o YouTube bloqueando la conexión.

**Solución:**
- Verificar conexión a internet
- Puede que YouTube esté bloqueando la IP

### Error: "Archivo no encontrado"

El archivo se borró antes de poder descargarlo.

**Solución:**
- Los archivos se borran después de 2 horas
- Descarga el archivo inmediatamente después de que aparezca el botón

---

## Siguiente paso

Para ver términos técnicos, lee [Glosario](glosario.md).
