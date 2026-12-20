# Flujo de Datos

Este documento explica paso a paso cómo los datos viajan desde que el usuario hace una petición hasta que recibe el archivo descargado.

---

## Flujo Completo: Descarga por Web

### Paso 1: El usuario envía una URL

El usuario abre la página web, ingresa una URL de YouTube en el formulario y hace clic en "Procesar".

```
┌─────────────────────────────────────┐
│  NAVEGADOR                          │
│                                     │
│  ┌─────────────────────────────┐   │
│  │  URL: [https://youtu.be/...]│   │
│  │  Formato: [MP3 ▼]          │   │
│  │  [Procesar]                │   │
│  └─────────────────────────────┘   │
│                                     │
└─────────────────────────────────────┘
```

### Paso 2: JavaScript captura el evento (AJAX)

Cuando se hace clic en "Procesar", JavaScript:
1. Evita que el formulario se envíe de forma tradicional
2. Oculta el formulario
3. Muestra la pantalla de carga
4. Envía los datos al servidor usando `fetch()`

```javascript
// Este es el código que se ejecuta en el navegador
fetch('/', {
    method: 'POST',
    headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
        'X-Requested-With': 'XMLHttpRequest'
    },
    body: 'url=' + encodeURIComponent('https://youtu.be/...') + '&formato=mp3'
})
```

### Paso 3: Flask recibe la petición POST

En `app.py`, la función `formulario()` recibe los datos:

```python
@app.route('/', methods=['GET', 'POST'])
def formulario():
    url = request.form.get('url')        # "https://youtu.be/..."
    formato = request.form.get('formato')  # "mp3"

    # Validación: formato permitido y URL de YouTube
    if formato not in ('mp3', 'mp4') or not es_url_youtube(url):
        return "Error de validación", 400

    # Crear un ID único para esta sesión
    session_id = f"web_{uuid.uuid4().hex}"
    # Ejemplo: "web_0fac961c2cf14365ba21073afeb401e8"
```

### Paso 4: Se registra en el diccionario de estados

Flask guarda el estado inicial en un diccionario:

```python
estados_descarga = {}

# Se guarda el estado inicial
estados_descarga[session_id] = {
    'estado': 'en_cola',
    'posicion': 0,
    'archivo': None
}
```

### Paso 5: Se agrega a la cola de descargas

```python
# Se llama a la cola con un callback para actualizar el estado web
def callback_estado(estado, **kwargs):
    estado_callback_web(estado, session_id, **kwargs)

cola_descargas.agregar(
    session_id,  # "web_0fac961c2cf14365ba21073afeb401e8"
    url,         # "https://youtu.be/..."
    formato,     # "mp3"
    estado_callback=callback_estado
)
```

### Paso 6: La cola procesa (en un hilo separado)

El **worker** de la cola (que corre en un hilo separado) hace:

1. Saca la solicitud de la cola
2. Llama a `download_mp3(url, formato)`
3. Cuando termina, actualiza el estado

```python
# En cola_descargas.py - método _worker()

# 1. Obtener la solicitud (bajo lock)
solicitud = self.cola.get()
solicitud.posicion = 0
self.procesando = True

# 2. Descargar
archivo = download_mp3(solicitud.url, solicitud.formato)

# 3. Notificar al callback (el callback web actualiza estados_descarga)
solicitud.estado_callback("completado", archivo=archivo)
```

Cada proceso (Flask o Telegram) tiene su propia cola y su propio worker. En
`MODO=ambos` puede haber hasta dos descargas simultáneas (una por proceso) y
el límite total de solicitudes activas es `2 × MAX_COLA_DESCARGAS`. Cada
descarga usa un nombre de archivo único por petición para evitar colisiones.

### Paso 7: Flask responde al navegador

Flask devuelve un JSON al navegador:

```json
{
    "session_id": "web_0fac961c2cf14365ba21073afeb401e8",
    "posicion": 0
}
```

### Paso 8: El navegador comienza a hacer polling

JavaScript recibe el `session_id` y comienza a preguntar cada 2-3 segundos:

```
Navegador: ¿Ya terminó?
Servidor: {"estado": "descargando", "posicion": 1, "archivo": null}

Navegador: ¿Ya terminó? (3 seg)
Servidor: {"estado": "avance_cola", "posicion": 0, "archivo": null}

Navegador: ¿Ya terminó? (3 seg)
Servidor: {"estado": "completado", "archivo": "/descargar?archivo=%2Fapp%2Fdownloads%2Fcancion.mp3"}
```

### Paso 9: Se muestra el resultado

Cuando el navegador recibe `estado: "completado"`:

1. Oculta la pantalla de carga
2. Muestra la pantalla de resultado
3. Configura el botón de descargar con la ruta del archivo

```
┌─────────────────────────────────────┐
│  ¡Archivo descargado correctamente!│
│                                     │
│  [Descargar archivo]               │
│                                     │
│  [Nueva descarga]                  │
└─────────────────────────────────────┘
```

### Paso 10: El usuario descarga el archivo

Cuando el usuario hace clic en "Descargar archivo":

1. El navegador pide `/descargar?archivo=%2Fapp%2Fdownloads%2Fcancion.mp3`
2. Flask valida con `ruta_descarga_segura()` que la ruta está dentro de `downloads/` y es un fichero
3. Flask envía el archivo con `send_file()`
4. El navegador inicia la descarga

---

## Resumen Visual del Flujo

```
┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐
│Usuario  │───▶│JS/AJAX  │───▶│ Flask   │───▶│  Cola   │───▶│ yt-dlp  │
│envía URL│    │envía POST│   │crea ID  │    │ lo guarda│   │ descarga│
└─────────┘    └─────────┘    └─────────┘    └─────────┘    └─────────┘
                                                                    │
┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐          │
│Usuario  │◀───│JS/ polling│◀───│ Flask   │◀───│  Cola   │◀─────────┘
│recibe   │    │pregunta   │   │responde │    │actualiza│
│archivo  │    │estado     │   │estado   │    │estado   │
└─────────┘    └─────────┘    └─────────┘    └─────────┘
```

---

## Código Completo del Flujo

### En el navegador (JavaScript)

```javascript
// 1. Enviar datos
fetch('/', {
    method: 'POST',
    headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
        'X-Requested-With': 'XMLHttpRequest'
    },
    body: 'url=' + encodeURIComponent(url) + '&formato=mp3'
})
.then(r => r.json())
.then(data => {
    if (data.error) return mostrarError(data.error);

    // 2. Guardar session_id
    sessionId = data.session_id;
    sessionStorage.setItem('sessionId', sessionId);

    // 3. Comenzar polling
    verificarEstado();
});

function verificarEstado() {
    fetch('/estado_descarga?session_id=' + sessionId)
    .then(r => r.json())
    .then(data => {
        if (data.estado === 'completado') {
            // 4. Mostrar resultado
            mostrarBoton(data.archivo);
        } else if (data.estado === 'error') {
            mostrarError(data.archivo || 'Error desconocido');
        } else {
            // 5. Seguir preguntando
            setTimeout(verificarEstado, 3000);
        }
    });
}
```

### En el servidor (Python)

```python
# app.py

@app.route('/', methods=['GET', 'POST'])
def formulario():
    url = request.form.get('url')
    formato = request.form.get('formato')

    if formato not in FORMATOS_PERMITIDOS:
        return jsonify({'error': 'Formato no válido'}), 400
    if not es_url_youtube(url):
        return jsonify({'error': 'Solo se aceptan URLs de YouTube.'}), 400

    # Crear ID único
    session_id = f"web_{uuid.uuid4().hex}"

    # Guardar estado inicial
    estados_descarga[session_id] = {'estado': 'en_cola', 'posicion': 0, 'archivo': None}

    # Agregar a cola con callback de estado
    def callback_estado(estado, **kwargs):
        estado_callback_web(estado, session_id, **kwargs)

    exito, posicion = cola_descargas.agregar(
        session_id, url, formato, estado_callback=callback_estado
    )
    if not exito:
        return jsonify({'error': posicion}), 400

    return jsonify({'session_id': session_id, 'posicion': posicion})

@app.route('/estado_descarga')
def estado_descarga():
    session_id = request.args.get('session_id')
    if session_id and session_id in estados_descarga:
        return jsonify(estados_descarga[session_id])
    return jsonify({'estado': 'desconocido'})
```

---

## Diferencias con Telegram

El flujo en Telegram es similar pero con algunas diferencias:

| Aspecto | Web | Telegram |
|---------|-----|----------|
| Cómo se comunica | AJAX + Polling | API de Telegram |
| Cómo pregunta estado | fetch() cada 3-5 seg | Callback de estado de la cola |
| Cómo envía archivo | Botón de descarga | Envío directo de archivo |
| Sesión | session_id UUID en la URL | user_id de Telegram |

---

## Siguiente paso

Para entender mejor el código de cada componente, lee [Componentes del Código](componentes-codigo.md).
