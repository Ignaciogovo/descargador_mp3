# Conceptos Básicos

Este documento explica los conceptos técnicos fundamentales que usa el proyecto. Está escrito para personas que están aprendiendo programación.

---

## 1. Threading (Hilos)

### ¿Qué es?

Imagina que tienes un restaurante con un solo camarero. Si hay muchos clientes, el camarero tiene que atender mesas una por una y los clientes esperan mucho.

Un **hilo (thread)** es como un trabajador adicional. Si tienes 2 hilos, es como tener 2 camareros atendiendo al mismo tiempo.

### En nuestro proyecto

Cuando descargas un video de YouTube, puede tardar varios minutos. Si solo tuviéramos un hilo, el servidor web se quedaría "congelado" mientras descarga y no podría atender a otros usuarios.

Con **threading**, la descarga se hace en un hilo separado (en segundo plano) y el servidor web puede seguir atendiendo otras peticiones.

### Ejemplo visual

```
SIN threading:
┌─────────────────────────────────────────────┐
│ Usuario 1: Quiero descargar video            │
│ → Servidor: Okay, descargo (espera 3 min)   │
│ Usuario 2: ¿PuedoDescargar?                 │
│ → Servidor: Esperá, estoy ocupado           │
│ Usuario 3: ¿Hay alguien?                     │
│ → Servidor: Esperá...                       │
└─────────────────────────────────────────────┘

CON threading:
┌─────────────────────────────────────────────┐
│ Usuario 1: Quiero descargar video            │
│ → Servidor: Lo pongo en segundo plano       │
│ Usuario 2: ¿Puedo descargar?                 │
│ → Servidor: Sí, ahora te atiendo             │
│ Usuario 3: Hola                              │
│ → Servidor: Hola! En qué te ayudo?          │
│                                             │
│ (Mientras tanto, en otro hilo:)             │
│ [Hilo 2: Descargando video... 50%... 100%] │
└─────────────────────────────────────────────┘
```

### En código

```python
import threading

# Crear un hilo que ejecute una función
hilo = threading.Thread(target=mi_funcion, args=(arg1,))
hilo.start()  # Iniciar el hilo

# El programa principal continúa mientras el hilo trabaja
print("El hilo está trabajando en segundo plano")
```

---

## 2. Colas (Queue)

### ¿Qué es?

Una **cola** es como la fila del cine. La primera persona que llega es la primera en entrar. Las personas vienen una por una.

### En nuestro proyecto

Si 10 usuarios quieren descargar al mismo tiempo, no podemos descargar todos a la vez (consumiría mucha memoria y CPU). En cambio, ponemos las descargas en una **cola** y las procesamos una por una.

### Ejemplo visual

```
Cola de descargas:
┌──────────────────────────────┐
│ 1. Video de María    ← Próximo a procesar │
│ 2. Video de Juan            │
│ 3. Video de Pedro           │
│ 4. Video de Ana             │
│ ...                         │
└──────────────────────────────┘
```

### En código

```python
import queue

# Crear una cola
mi_cola = queue.Queue()

# Agregar elemento a la cola
mi_cola.put("Video de María")

# Sacar elemento de la cola
siguiente = mi_cola.get()  # "Video de María"
```

---

## 3. AJAX (Asynchronous JavaScript and XML)

### ¿Qué es?

Normalmente, cuandoenvías un formulario en una página web, la página se **re carga** (se refresca completamente). Es como cuando completas un formulario y le das "enviar" y la página parpadea.

**AJAX** permite enviar datos al servidor y recibir respuesta **sin recargar la página**. Es como una conversación silenciosa entre el navegador y el servidor.

### Diferencia

| Sin AJAX | Con AJAX |
|----------|----------|
| Envías formulario → La página parpadea → Aparece resultado | Envías datos → La página sigue igual → Aparece resultado suavemente |
| La página se recarga completamente | Solo cambia lo que necesita cambiar |
| Más lento, experiencia entrecortada | Más rápido, experiencia fluida |

### En nuestro proyecto

Cuando haces clic en "Procesar" en la web:

1. **Sin AJAX**: La página se recarga, pierdes el estado, la pantalla de carga desaparece
2. **Con AJAX**: La pantalla de carga se queda visible, el formulario se oculta, y cuando termina aparece el botón de descargar

### En código (JavaScript)

```javascript
// Sin AJAX (forma tradicional)
<form action="/ruta" method="POST">
    <button type="submit">Enviar</button>
</form>

// Con AJAX (fetch)
fetch('/ruta', {
    method: 'POST',
    body: 'datos=valor'
})
.then(response => response.json())
.then(data => {
    console.log('El servidor respondió:', data);
});
```

---

## 4. Polling (Sondeo)

### ¿Qué es?

**Polling** es como preguntar "¿yaTerminé?" cada cierto tiempo.

Imagina que pides una pizza y llamas cada 5 minutos para preguntar "¿ya llega?". Eso es polling.

### En nuestro proyecto

Cuando inicias una descarga, el navegador no sabe cuándo terminará. Entonces, cada pocos segundos le pregunta al servidor: "¿ya terminó la descarga?"

- Si el servidor dice "sí, aquí está el archivo", el navegador muestra el botón de descargar
- Si el servidor dice "todavía está descargando", el navegador espera y vuelve a preguntar en unos segundos

### Ejemplo visual

```
Navegador: ¿Ya terminó la descarga?
Servidor: No, todavía...
Navegador: ¿Ya terminó? (3 segundos después)
Servidor: No, todavía...
Navegador: ¿Ya terminó? (3 segundos después)
Servidor: ¡Sí! Aquí tienes el archivo
Navegador: ¡Perfecto! Mostrar botón de descarga
```

### En código (JavaScript)

```javascript
function verificarEstado() {
    fetch('/estado_descarga')
        .then(response => response.json())
        .then(data => {
            if (data.estado === 'completado') {
                // ¡Terminó! Mostrar resultado
                mostrarBotonDescargar(data.archivo);
            } else {
                // Todavía no termina, preguntar en 3 segundos
                setTimeout(verificarEstado, 3000);
            }
        });
}
```

### Alternativa al polling: WebSockets

Existe una tecnología más moderna llamada **WebSockets** que permite que el servidor "empuje" la información al navegador sin que el navegador pregunte. Pero polling es más simple de implementar y funciona bien para casos simples como este.

---

## 5. Callback (Función de Retrollamada)

### ¿Qué es?

Un **callback** es como dejar una nota de teléfono para que alguien te llame cuando termine algo.

Imagina que dejas un recado: "Cuando llegue mi pedido, llámame al 123456789". Cuando llegue el pedido, la persona te llama. Ese "llámame" es el callback.

### En nuestro proyecto

Cuando se añade una descarga a la cola, le pasamos una función de callback. Cuando la descarga cambia de estado o termina, la cola "llama" a esa función para notificarnos.

### En código

```python
def mi_callback(estado, **kwargs):
    """Se llama cuando cambia el estado o termina la descarga"""
    print(f"Estado: {estado}")
    print(f"Posición: {kwargs.get('posicion', 0)}")
    print(f"Archivo: {kwargs.get('archivo')}")

# Pasamos la función como argumento
cola.agregar("usuario", url, formato, estado_callback=mi_callback)

# Cuando termine la descarga, la cola llamará:
# mi_callback("completado", archivo="downloads/video.mp3")
```

---

## 6. API (Application Programming Interface)

### ¿Qué es?

Una **API** es un conjunto de reglas que permite que dos programas hablen entre sí.

Es como el menú de un restaurante: el cliente (navegador) puede pedir al chef (servidor) ciertos platos (recursos) de una lista específica.

### En nuestro proyecto

El servidor Flask tiene varias "rutas" que funcionan como una API:

| Ruta | Qué hace |
|------|----------|
| `GET /` | Devuelve la página web |
| `POST /` | Recibe URL y formato, inicia descarga |
| `GET /estado_descarga?session_id=xxx` | Devuelve el estado de una descarga |
| `GET /descargar?archivo=xxx` | Devuelve el archivo para descargar |

### Ejemplo de llamada API

```javascript
// El navegador llama a la API de estado
fetch('/estado_descarga?session_id=web_0fac961c2cf14365ba21073afeb401e8')

// El servidor responde con JSON
{
    "estado": "descargando",
    "posicion": 1,
    "archivo": null
}
```

---

## 7. Session y SessionStorage

### ¿Qué es?

**Session** (sesión) es como una tarjeta de identificación temporal. Cuando visitas una página web, el servidor te da una ID única para identificarte.

**SessionStorage** es una forma de guardar datos en el navegador que dura solo mientras la pestaña está abierta.

### En nuestro proyecto

Cada vez que inicias una descarga, se crea un `session_id` único con `uuid.uuid4().hex`:
```
web_0fac961c2cf14365ba21073afeb401e8
  ↑     ↑
  web   identificador aleatorio UUID
```

Este ID se guarda en el navegador (sessionStorage) para que podamos preguntar al servidor "¿qué pasa con la descarga #web_0fac961c2cf14365ba21073afeb401e8?"

---

## 8. Multiprocessing vs Threading

### ¿Cuál es la diferencia?

- **Threading**: Múltiples "hilos" en el mismo proceso. Comparten memoria.
- **Multiprocessing**: Múltiples "procesos" separados. No comparten memoria.

### En código (Python)

```python
import threading    # Hilos (comparten memoria)
import multiprocessing  # Procesos (memoria separada)

# Threading
hilo = threading.Thread(target=funcion)
hilo.start()

# Multiprocessing  
proceso = multiprocessing.Process(target=funcion)
proceso.start()
```

### Cuándo usar cada uno

- **Threading**: Para tareas que esperan I/O (descargas, lectura de archivos)
- **Multiprocessing**: Para tareas que necesitan mucha CPU (procesamiento de datos)

En nuestro proyecto usamos ambos:
- `cola_descargas.py` usa **threading** para procesar descargas
- `start.py` usa **multiprocessing** para ejecutar Flask y Telegram en procesos separados

---

## Resumen rápido

| Concepto | Definición simple |
|----------|-------------------|
| Threading | Hacer varias cosas al mismo tiempo |
| Cola | Fila de espera (primero en llegar, primero en salir) |
| AJAX | Enviar/recibir datos sin recargar la página |
| Polling | Preguntar "¿ya terminaste?" cada cierto tiempo |
| Callback | Función que se ejecuta cuando algo termina |
| API | Manera de comunicarse entre programas |
| Session | Identificador temporal de usuario |

---

## Siguiente paso

Ahora que conoces los conceptos básicos, puedes continuar con [Arquitectura del Sistema](arquitectura.md) para ver cómo estos conceptos se unen en el proyecto.
