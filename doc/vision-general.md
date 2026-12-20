# Visión General del Proyecto

## ¿Qué es este programa?

El **Descargador MP3** es una aplicación que te permite descargar videos de YouTube en formato MP3 (audio) o MP4 (video) desde una interfaz web o desde un bot de Telegram.

## ¿Por qué existe?

Existen muchos servicios online para descargar videos, pero:
- Tienen publicidad abusiva
- Pueden ser inseguros (malware, phishing)
- Pueden desaparecer en cualquier momento

Este proyecto te permite tener tu propio servicio de descarga en tu computadora o servidor, con control total.

## ¿Qué puede hacer?

1. **Interfaz Web** - Una página web donde introduces una URL de YouTube y descargas el archivo
2. **Bot de Telegram** - Un bot al que le envías una URL y te responde con el archivo descargado
3. **Sistema de Cola** - Si hay varias descargas, se procesan una detrás de otra
4. **Limpieza Automática** - Los archivos se borran después de 2 horas para no llenar el disco

## ¿Qué tecnologías usa?

| Tecnología | Para qué sirve |
|------------|----------------|
| **Python** | Lenguaje de programación principal |
| **Flask** | Servidor web (crear la página web) |
| **yt-dlp** | Biblioteca para descargar videos de YouTube |
| **Telegram Bot API** | Para crear el bot de Telegram |
| **Threading** | Para procesar descargas en segundo plano (una cada vez) |
| **Docker** | Para empaquetar la aplicación |

## Modos de ejecución

El programa puede ejecutarse de tres formas:

1. **Solo Web** (`MODO=web`) - Solo la interfaz web
2. **Solo Telegram** (`MODO=telegram`) - Solo el bot de Telegram
3. **Ambos** (`MODO=ambos`) - Web y Telegram (el más común)

## ¿Quién puede usarlo?

- Personas que quieren descargar sus videos favoritos sin depender de servicios externos
- Desarrolladores que quieren aprender cómo funciona una aplicación de descarga
- Cualquiera que tenga un servidor y quiera ofrecer un servicio de descarga

## Limitaciones

- No puede descargar videos que requieren iniciar sesión en YouTube (videos privados o con restricción de edad)
- Solo funciona con YouTube (actualmente no soporta otras plataformas)
- Necesita conexión a internet para funcionar

## Estructura básica

```
descargador_mp3/
├── app/
│   ├── app.py              # Servidor web (Flask)
│   ├── cola_descargas.py  # Sistema de colas
│   ├── gestion_download.py # Descarga de videos
│   ├── telegram_bot.py    # Bot de Telegram
│   └── start.py           # Punto de entrada
├── doc/                   # Esta documentación
└── app/downloads/         # Carpeta donde se guardan los archivos
```

---

## Siguiente paso

Ahora que sabes qué hace el programa, es hora de entender **cómo funciona internamente**. 

En el siguiente documento ([Conceptos Básicos](conceptos-basicos.md)) explicaremos los términos técnicos que necesitas saber: **Threading**, **AJAX**, **Polling**, **Callback** y **API**.
