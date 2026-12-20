# Interfaz Web

Este documento explica cómo funciona la página web del proyecto.

---

## Estructura de la Página

La página tiene 4 secciones (`formulario`, `loading`, `enlace-descarga` y `mensaje-error`) que se muestran/ocultan según el estado:

```
┌────────────────────────────────────────────────────┐
│                    ENCABEZADO                       │
│              "Descargador MP3"                     │
└────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────┐
│  1. FORMULARIO (visible inicialmente)            │
│  ┌────────────────────────────────────────────┐   │
│  │ URL: [________________________]             │   │
│  │ Formato: [MP3 ▼]                           │   │
│  │ [Procesar]                                  │   │
│  └────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────┐
│  2. PANTALLA DE CARGA (visible mientras descarga)│
│  ┌────────────────────────────────────────────┐   │
│  │ Procesando, por favor espera...            │   │
│  │ Posición en cola: 1                        │   │
│  │ [Animación de carga]                       │   │
│  └────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────┐
│  3. RESULTADO (visible cuando termina)            │
│  ┌────────────────────────────────────────────┐   │
│  │ ¡Archivo descargado correctamente!         │   │
│  │ [Descargar archivo]                        │   │
│  │ [Nueva descarga]                           │   │
│  └────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────┐
│  4. ERROR (visible si hay error)                  │
│  ┌────────────────────────────────────────────┐   │
│  │ [Mensaje de error]                         │   │
│  └────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────┘
```

---

## Cómo funciona el JavaScript

### Iniciar Descarga (AJAX)

Cuando el usuario hace clic en "Procesar":

```javascript
function iniciarDescarga(event) {
    // 1. Evitar que el formulario se envíe de forma tradicional
    event.preventDefault();

    // 2. Obtener valores del formulario
    const url = document.getElementById('url').value;
    const formato = document.getElementById('formato').value;
    if (!url) return;

    // 3. Limpiar sesión anterior y mostrar pantalla de carga
    sessionId = "";
    sessionStorage.removeItem('sessionId');
    mostrarCarga();

    // 4. Enviar datos al servidor (AJAX - sin recargar página)
    fetch('/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
            'X-Requested-With': 'XMLHttpRequest'
        },
        body: 'url=' + encodeURIComponent(url) +
              '&formato=' + encodeURIComponent(formato)
    })
    .then(response => response.json())
    .then(data => {
        if (data.error) {
            mostrarError(data.error);
        } else if (data.session_id) {
            sessionId = data.session_id;
            sessionStorage.setItem('sessionId', sessionId);
            verificarEstado();
        }
    })
    .catch(() => mostrarError('Error al iniciar la descarga'));

    return false;
}
```

### Verificar Estado (Polling)

```javascript
function verificarEstado() {
    if (!sessionId) return;
    
    // 1. Preguntar al servidor por el estado
    fetch('/estado_descarga?session_id=' + sessionId)
    .then(response => response.json())
    .then(data => {
        // 2. Según el estado, hacer algo diferente
        
        if (data.estado === 'completado' && data.archivo) {
            // ¡Terminó! Mostrar botón de descarga
            ocultarCarga();
            document.getElementById('formulario').style.display = 'block';
            document.getElementById('enlace-descarga').style.display = 'block';
            document.getElementById('btn-descargar').href = data.archivo;
            sessionStorage.removeItem('sessionId');
            sessionId = "";
        }
        else if (data.estado === 'error') {
            mostrarError(data.archivo || 'Error desconocido');
        }
        else if (data.estado === 'descargando') {
            document.getElementById('loading').querySelector('p:last-of-type').textContent = 'Descargando...';
            setTimeout(verificarEstado, 3000);
        }
        else if (data.estado === 'avance_cola') {
            document.getElementById('loading').querySelector('p:last-of-type').textContent =
                'Tu descarga ha avanzado. Nueva posición: ' + data.posicion;
            setTimeout(verificarEstado, 3000);
        }
        else if (data.estado === 'en_cola') {
            document.getElementById('loading').querySelector('p:last-of-type').textContent =
                'Posición en cola: ' + data.posicion;
            setTimeout(verificarEstado, 5000);
        }
        else {
            setTimeout(verificarEstado, 2000);
        }
    })
    .catch(() => setTimeout(verificarEstado, 2000));
}
```

---

## Ciclo de Vida de una Descarga

```
┌──────────────┐
│ Usuario hace │
│ clic en      │
│ "Procesar"   │
└──────┬───────┘
       │
       ▼
┌──────────────┐     ┌──────────────┐
│ Mostrar      │     │ Ocultar      │
│ pantalla de  │ ──▶ │ formulario   │
│ carga        │     │              │
└──────┬───────┘     └──────────────┘
       │
       ▼
┌──────────────┐
│ AJAX POST /  │
│ (enviar URL) │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ Servidor     │
│ devuelve     │
│ session_id   │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ Iniciar      │◀───────────────────────┐
│ polling      │                        │
└──────┬───────┘                        │
       │                                │
       ▼                                │
┌──────────────┐     ┌──────────────┐   │
│ GET          │     │ "descargando"│───┼──│──▶ setTimeout(3s)
│ /estado_desc │     │ o "en_cola"  │   │
└──────┬───────┘     └──────────────┘   │
       │                                │
       ▼                                │
┌──────────────┐                        │
│ ¿estado ===  │                        │
│ completado?  │                        │
└──────┬───────┘                        │
  │││         │                         │
  │││ Sí      │ No                      │
  ▼▼▼         ▼                         │
┌──────┐   ┌──────────┐                 │
│Mostrar│   │Seguir    │────────────────┘
│result.│   │polling   │
└──────┘   └──────────┘
```

---

## Variables de JavaScript

| Variable | Qué guarda |
|----------|------------|
| `sessionId` | Identificador único de esta sesión de descarga (`web_<uuid>`) |
| `sessionStorage` | Almacenamiento del navegador que persiste mientras la pestaña está abierta |

Las funciones auxiliares del HTML son `mostrarCarga()`, `ocultarCarga()` y `mostrarError(mensaje)`.
El servidor valida que la URL sea de YouTube y que el formato sea `mp3` o `mp4`;
si no, devuelve HTTP 400 con `{error: ...}`.

---

## Problemas Comunes y Soluciones

### Problema: La pantalla de carga desaparece rápido

**Causa:** La página se está recargando (no funciona AJAX)

**Solución:** 
- Verificar que el `event.preventDefault()` se ejecuta
- Revisar la consola del navegador (F12) por errores

### Problema: No aparece el botón de descargar

**Causa:** El polling no está funcionando o el sessionId no se guarda

**Solución:**
- Revisar la consola del navegador
- Verificar que el endpoint `/estado_descarga` responde correctamente

### Problema: El botón de descargar no hace nada

**Causa:** La URL del archivo está mal

**Solución:**
- Verificar que `data.archivo` tiene el valor correcto
- Revisar la consola para ver la URL

---

## Siguiente paso

Para entender cómo funciona el bot de Telegram, lee [Bot de Telegram](telegram-bot.md).
