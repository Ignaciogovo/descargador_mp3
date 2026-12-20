# Arquitectura del Sistema

## Visión General

El proyecto sigue una arquitectura de **cliente-servidor** con un sistema de **cola de tareas** en el backend.

```
┌─────────────────────────────────────────────────────────────────┐
│                        USUARIO                                   │
│                                                                  │
│    ┌─────────────────┐           ┌─────────────────┐              │
│    │   Navegador    │           │     Telegram    │              │
│    │   (Web UI)     │           │      (Bot)      │              │
│    └────────┬────────┘           └────────┬────────┘              │
│             │                             │                       │
│             │ AJAX + Polling              │ API de Telegram      │
│             ▼                             ▼                       │
├─────────────────────────────────────────────────────────────────┤
│                        SERVIDOR                                  │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │                    Flask (app.py)                       │    │
│  │                                                          │    │
│  │  ┌──────────────┐    ┌──────────────┐                   │    │
│  │  │  INTERFAZ    │    │   API REST   │                   │    │
│  │  │   WEB        │    │   (endpoints)│                   │    │
│  │  └──────┬───────┘    └──────┬───────┘                   │    │
│  │         │                   │                             │    │
│  └─────────┼───────────────────┼─────────────────────────────┘    │
│            │                   │                                  │
│            ▼                   ▼                                  │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │              COLA DE DESCARGAS (cola_descargas.py)      │    │
│  │                                                           │    │
│  │    ┌─────────┐   ┌─────────┐   ┌─────────┐              │    │
│  │    │Solicitud│   │Solicitud│   │Solicitud│   ...       │    │
│  │    │   #1    │ → │   #2    │ → │   #3    │              │    │
│  │    └─────────┘   └─────────┘   └─────────┘              │    │
│  │                                                          │    │
│  │              Worker (hilo separado)                      │    │
│  └──────────────────────┬──────────────────────────────────┘    │
│                         │                                           │
│                         ▼                                           │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │          GESTIÓN DE DESCARGA (gestion_download.py)      │    │
│  │                                                           │    │
│  │   yt-dlp + FFmpeg                                        │    │
│  │   (Descarga el video, extrae audio si es MP3)           │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │    downloads/   │
                    │  (archivos)     │
                    └─────────────────┘
```

---

## Componentes Principales

### 1. start.py - Punto de Entrada

Es el **director de orquesta**. Se encarga de:
- Leer la configuración (qué modo usar)
- Iniciar el proceso de Flask
- Iniciar el proceso de Telegram Bot
- Iniciar el hilo de limpieza

```
start.py
├── Lee MODO de entorno (web/telegram/ambos)
├── Inicia hilo de limpieza (cada 10 min)
├── Si MODO = web → inicia proceso Flask
├── Si MODO = telegram → inicia proceso Bot
└── Si MODO = ambos → inicia ambos procesos
```

### 2. app.py - Servidor Flask

Maneja la **interfaz web** y la **API**:

| Endpoint | Método | Función |
|----------|--------|---------|
| `/` | GET | Muestra la página web |
| `/` | POST | Recibe URL, inicia descarga |
| `/estado_descarga` | GET | Devuelve estado de descarga |
| `/descargar` | GET | Envía archivo para descargar |

**Estados posibles de una descarga:**
- `en_cola` - Esperando su turno (posición derivada de la cola)
- `descargando` - Descargando el archivo
- `completado` - Terminó exitosamente
- `error` - Falló algo
- `desconocido` - La sesión no existe, ya no está activa o caducó

`avance_cola` es un estado interno que la cola envía a los callbacks; la web
deriva `en_cola`/`descargando` consultando la posición real.

### 3. cola_descargas.py - Sistema de Cola

Gestiona las descargas de forma ordenada:

```
Usuario 1 → cola.agregar() → [Solicitud #1] ─┐
Usuario 2 → cola.agregar() → [Solicitud #2] ─┼──→ Worker procesa una
Usuario 3 → cola.agregar() → [Solicitud #3] ─┘     a la vez
```

Características:
- Usa `queue.Queue` de Python (seguro para hilos)
- Cada proceso tiene su propia cola y su propio worker: un worker procesa
  una descarga a la vez dentro de su proceso
- En `MODO=ambos`, Flask y Telegram tienen colas independientes, por lo que
  el límite efectivo es `2 × MAX_COLA_DESCARGAS`
- Cada descarga usa un nombre de archivo único por petición para evitar
  colisiones entre workers
- Notifica al cliente cuando cambia el estado

### 4. gestion_download.py - Descargador

Hace el trabajo pesado:
- Conecta con YouTube usando yt-dlp
- Descarga el video (reintenta con otro cliente de YouTube si recibe un 403)
- Convierte a MP3 si es necesario (usa FFmpeg)
- Devuelve la ruta del archivo

### 5. telegram_bot.py - Bot de Telegram

Bot conversacional:
- El usuario le envía una URL
- El bot pregunta: "¿MP3 o MP4?"
- El usuario elige
- El bot descarga y envía el archivo

---

## Flujo de Datos

### Flujo Web (Interfaz Gráfica)

```
1. Usuario abre http://localhost:5000
   │
   └─→ Flask devuelve index.html (formulario)
        │
2. Usuario ingresa URL y hace clic en "Procesar"
   │
   └─→ JavaScript (AJAX) envía POST a /
        │
3. Flask crea session_id y agrega a cola
   │
   └─→ Devuelve JSON {session_id: "web_xxx"}
        │
4. JavaScript guarda session_id y empieza a hacer polling
   │
   └─→ Cada 2-3 seg: GET /estado_descarga?session_id=xxx
        │
5. Cuando termina, JavaScript muestra botón de descargar
   │
   └─→ Usuario hace clic → GET /descargar?archivo=xxx
        │
6. Flask envía el archivo
```

### Flujo Telegram

```
1. Usuario envía URL al bot
   │
2. Bot muestra botones: [MP3] [MP4]
   │
3. Usuario hace clic en un botón
   │
4. Bot agrega a cola y responde con posición
   │
5. La cola notifica los cambios de estado mediante callback
   │
6. Cuando termina, el callback envía el archivo
```

---

## Patrones de Diseño Usados

### 1. Singleton

`cola_descargas` es un **objeto único** compartido:

```python
# En cola_descargas.py
cola_descargas = ColaDescargas()  # Una instancia por proceso

# En otros archivos
from cola_descargas import cola_descargas  # Reutiliza la misma instancia
```

### 2. Callback

El sistema de cola llama a funciones definidas por el llamador:

```python
# El cliente define qué hacer cuando cambie el estado
def mi_callback(estado, **kwargs):
    print(f"Estado: {estado}")

cola.agregar("usuario", url, formato, estado_callback=mi_callback)
```

### 3. Patrón Productor-Consumidor

- **Productores**: Los usuarios que piden descargas
- **Cola**: El buffer entre producción y consumo
- **Consumidor**: El worker que procesa una descarga a la vez

---

## Siguiente paso

Para entender mejor cómo fluyen los datos, lee [Flujo de Datos](flujo-de-datos.md).

O si quieres ver el código específico de cada archivo, ve a [Componentes del Código](componentes-codigo.md).
