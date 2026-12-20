# Glosario

Este documento define los términos técnicos usados en el proyecto.

---

## A

### AJAX (Asynchronous JavaScript and XML)
Técnica que permite enviar y recibir datos del servidor sin recargar la página web. En el proyecto se usa `fetch()` en JavaScript.

**Ejemplo:** Cuando envías el formulario, la página no se refresca, solo aparece la pantalla de carga.

### API (Application Programming Interface)
Conjunto de reglas que permiten que dos programas se comuniquen. En este proyecto, Flask proporciona una API REST.

**Ejemplo:** El endpoint `/estado_descarga` es una API que devuelve el estado de la descarga.

---

## B

### Bot (Robot)
Programa automatizado que interactúa con usuarios. En Telegram, los bots responden a comandos y mensajes.

**Ejemplo:** El bot de Telegram del proyecto responde a `/start` y procesa URLs.

---

## C

### Callback (Función de Retrollamada)
Función que se pasa como argumento a otra función y se ejecuta después de que ocurre un evento.

**Ejemplo:** `cola.agregar(user_id, url, formato, estado_callback=mi_funcion)` ejecuta `mi_funcion` cuando cambia el estado o termina la descarga.

### Client-Server (Cliente-Servidor)
Arquitectura donde el cliente (navegador) pide algo al servidor, y el servidor responde.

**Ejemplo:** El navegador pide la página, Flask responde con HTML.

### Colas (Queue)
Estructura de datos donde el primer elemento en entrar es el primero en salir (FIFO - First In, First Out).

**Ejemplo:** Las descargas se procesan en orden de llegada.

---

## D

### Dockerfile
Archivo de texto que contiene instrucciones para crear una imagen de Docker.

**Ejemplo:** El Dockerfile del proyecto instala Python, Flask, yt-dlp, etc.

---

## E

### Endpoint
Una URL específica en un servidor que proporciona una función específica.

**Ejemplo:** `/estado_descarga` es un endpoint que devuelve el estado de descarga.

### Entorno (Environment)
Contexto donde se ejecuta un programa. Las variables de entorno configuran el comportamiento.

**Ejemplo:** `MODO=ambos` indica que se ejecutan ambos servicios.

---

## F

### FFmpeg
Programa y biblioteca para procesar video y audio. Se usa para convertir videos a MP3.

**Ejemplo:** yt-dlp usa FFmpeg para extraer audio de videos.

### Flask
Framework web ligero para Python. Se usa para crear el servidor web.

**Ejemplo:** `app = Flask(__name__)` crea la aplicación.

---

## G

### GIL (Global Interpreter Lock)
Mecanismo de Python que solo permite ejecutar un hilo de Python a la vez. Por eso usamos multiprocessing.

---

## H

### Handler (Manejador)
Función que responde a un evento o petición específica.

**Ejemplo:** `handle_callback()` maneja los clics en botones de Telegram.

### HTTP
Protocolo de comunicación entre cliente y servidor en la web.

**Métodos comunes:**
- `GET` - Pedir datos (visitar una página)
- `POST` - Enviar datos (enviar formulario)

---

## I

### IP (Internet Protocol)
Dirección única que identifica un dispositivo en una red.

**Ejemplo:** `192.168.1.5` es la IP de un ordenador en una red local.

---

## J

### JSON (JavaScript Object Notation)
Formato ligero para intercambiar datos. Se usa mucho en APIs.

**Ejemplo:**
```json
{"estado": "completado", "archivo": "video.mp3"}
```

---

## L

### Lock (Candado)
Mecanismo de sincronización que evita que dos hilos accedan a un recurso al mismo tiempo.

**Ejemplo:** `with self.lock:` asegura que solo un hilo modifique la cola.

---

## M

### Multiprocessing
Ejecutar múltiples procesos (programas) al mismo tiempo. Cada proceso tiene su propia memoria.

**Ejemplo:** Flask y Telegram se ejecutan en procesos separados.

### Módulo
Archivo Python con código que se puede importar en otros archivos.

**Ejemplo:** `from gestion_download import download_mp3`

---

## P

### Polling (Sondeo)
Técnica de preguntar repetidamente por el estado de algo.

**Ejemplo:** El navegador pregunta cada 3 segundos "¿ya terminó la descarga?"

### POST
Método HTTP para enviar datos al servidor.

**Ejemplo:** El formulario usa POST para enviar la URL.

### Proceso
Programa en ejecución. A diferencia de los hilos, los procesos tienen memoria separada.

---

## R

### Request (Petición)
Solicitud del cliente al servidor.

**Ejemplo:** Cuando visitas una página, tu navegador hace un request.

### Response (Respuesta)
Datos que el servidor envía al cliente.

**Ejemplo:** El HTML de la página es la response.

### Route (Ruta)
URL que maneja una función específica en Flask.

**Ejemplo:** `@app.route('/')` maneja la página principal.

---

## S

### Session (Sesión)
Período de tiempo donde un usuario interactúa con el servidor. Se identifica con un ID único.

**Ejemplo:** `session_id = "web_0fac961c2cf14365ba21073afeb401e8"`

### Singleton
Patrón de diseño donde solo existe una instancia de una clase.

**Ejemplo:** `cola_descargas` es un singleton - solo hay una cola en todo el programa.

### SSL/TLS
Protocolo de seguridad para conexiones cifradas. HTTPS usa SSL/TLS.

---

## T

### Thread (Hilo)
Secuencia de instrucciones que se ejecuta dentro de un proceso. Los hilos comparten memoria.

**Ejemplo:** El worker de la cola corre en un hilo separado.

### Threading
Biblioteca de Python para crear y manejar hilos.

### Token
Cadena única de caracteres que identifica algo (un usuario, un bot, una sesión).

**Ejemplo:** El token del bot de Telegram (`123456789:ABC...`).

---

## U

### URL (Uniform Resource Locator)
Dirección de un recurso en la web.

**Ejemplo:** `https://www.youtube.com/watch?v=dQw4w9WgXcQ`

---

## V

### Variable de Entorno
Valor configurable del sistema operativo que los programas pueden leer.

**Ejemplo:** `MODO=ambos` es una variable de entorno.

---

## Y

### yt-dlp
Biblioteca de Python para descargar videos de YouTube y otros sitios.

**Ejemplo:** `yt_dlp.YoutubeDL()` descarga el video.

---

##Otros términos

| Término | Significado |
|---------|-------------|
| Backend | Parte del servidor (Python, Flask) |
| Frontend | Parte del cliente (HTML, JavaScript) |
| Dockerfile | Receta para crear un contenedor |
| Contenedor | Entorno aislado donde corre la app |
| Docker | Plataforma para crear y ejecutar contenedores |
| Docker Compose | Herramienta para definir múltiples contenedores |

---

## Siguiente paso

Esta documentación ha terminado. Si quieres volver al inicio, lee [Índice](INDICE.md).
