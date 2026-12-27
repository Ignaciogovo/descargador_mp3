# Changelog

Todos los cambios relevantes del proyecto se documentan en este archivo.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).
Desde `v1.3.0` las versiones usan [SemVer](https://semver.org/lang/es/)
(`vMAJOR.MINOR.PATCH`). Las versiones anteriores (`v0.5`–`v1.2`) no seguían
SemVer estricto y se conservan con sus tags originales.

## [No publicado]

## [1.4.0] - 2026-12-27

### Cambiado

- Compose ya no monta el código (`./app:/app`): solo monta `app/config`,
  `app/logs` y `.env`. Las descargas quedan dentro del contenedor y se
  pierden al recrearlo.
- yt-dlp ya no imprime la barra de progreso (`noprogress`); se mantiene
  `verbose` para seguir diagnosticando los 403.
- Los logs de cola se escriben en un archivo por proceso
  (`cola_descargas_flask.log`, `cola_descargas_telegram.log`) y rotan cada
  medianoche con 7 días de retención, igual que `access.log`. Antes
  `cola_descargas.log` crecía sin límite porque los dos procesos rotaban el
  mismo archivo.
- La versión se muestra al arrancar (`[MAIN] Versión X.Y.Z`, leída de
  `VERSION`). La imagen ya no necesita `APP_VERSION`: se eliminan el build arg,
  la etiqueta de versión y el tag de imagen variable, que sin la variable
  quedaba en `dev`.
- Documentación: eliminados `doc/historial/`, `doc/componentes-codigo.md` y
  `doc/yt-dlp-referencia.txt`; guías, README y `AGENTS.md` actualizados.

### Corregido

- La web rechaza enlaces de listas y canales de YouTube. Antes aceptaba
  cualquier URL con dominio de YouTube, descargaba la lista entera y devolvía
  un enlace a un archivo que no existía.
- Telegram solo avisa del avance de cola a la descarga que va a empezar.
  Antes enviaba un mensaje a todas las que esperaban cada vez que terminaba
  una descarga.
- El renombrado del archivo descargado ya no falla si la ruta del proyecto
  contiene espacios u otros caracteres especiales.

## [1.3.1] - 2026-12-22

### Añadido

- Soporte opcional de cookies de YouTube en `app/config/cookies.txt` para
  superar la verificación de bot (`Sign in to confirm you're not a bot`).

### Corregido

- El error de verificación de bot ya no se muestra como restricción por edad.
- La web limpia el mensaje de error anterior al iniciar una nueva descarga.

## [1.3.0] - 2026-12-22

### Añadido

- `VERSION` como fuente única de la versión de la imagen y `CHANGELOG.md`.
- `pyproject.toml` con configuración de pytest y ruff.
- Logging centralizado y configuración de Docker en la raíz del proyecto
  (`Dockerfile`, `docker-compose.yml`, `requirements.txt`, `.dockerignore`).
- Validación centralizada de URLs de YouTube, nombres de archivo únicos por
  petición y supervisión de procesos de `start.py`.
- Tests de URLs, rutas, logging, configuración Docker y callbacks de Telegram.

### Cambiado

- Estructura normalizada: la infraestructura sale de `app/` y el `.env` vive en
  la raíz del proyecto (montado como `/app/.env` en el contenedor).
- Cola de descargas por proceso, callback de Telegram no bloqueante y limpieza
  de archivos por ruta absoluta.
- Documentación actualizada (README, AGENTS.md, guías de `doc/`) e historial
  movido a `doc/historial/`.

### Corregido

- Decorador de autorización, errores 400 de la web y `session_id`
  impredecible.
- Estética retro de la web (NES.css, Press Start 2P y GIF de carga).

## [1.2] - 2026-12-20

### Añadido

- Reintento de descargas con error 403 usando otros clientes de YouTube.

### Cambiado

- Documentación e instrucciones de instalación actualizadas.
- Configuración local de OpenCode y skills fuera de Git.

## [1.1] - 2026-12-17

### Añadido

- Verificación de certificados TLS en yt-dlp.
- Tests de la cola de descargas y límite de solicitudes activas.

### Corregido

- Errores 400 y `session_id` impredecible en la web.
- Validación de rutas de descarga y de URLs/formato en la web.
- La cola de descargas ya no pierde solicitudes.

## [1.0] - 2026-03-29

### Añadido

- Control de acceso opcional para Telegram (`CONTROL_ACCESO`).
- Límite de tamaño de archivo en el envío por Telegram y rotación de logs.

## [0.75] - 2026-03-29

### Añadido

- Control de acceso configurable desde el archivo `.env`.

## [0.5] - 2026-03-27

### Añadido

- Versión inicial: descarga con yt-dlp, bot de Telegram y control de acceso.
