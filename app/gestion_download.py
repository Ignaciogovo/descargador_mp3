import yt_dlp
import uuid

from archivos import renombrar_archivo
from rutas import CONFIG_DIR, DOWNLOADS_DIR


# yt-dlp depende de FFmpeg del sistema para procesar archivos multimedia:
# sudo apt update && sudo apt install ffmpeg

CLIENTES_REINTENTO = (None, ['visionos'], ['tv_samsung'])
RUTA_COOKIES = CONFIG_DIR / 'cookies.txt'


def _es_error_403(error):
    actual = error
    visitados = set()
    while actual is not None and id(actual) not in visitados:
        visitados.add(id(actual))
        if getattr(actual, "status", None) == 403 or getattr(actual, "code", None) == 403:
            return True
        if "HTTP Error 403" in str(actual) or "403: Forbidden" in str(actual):
            return True
        causa = getattr(actual, "cause", None) or getattr(actual, "__cause__", None)
        if causa is None:
            exc_info = getattr(actual, "exc_info", None)
            if isinstance(exc_info, tuple) and len(exc_info) > 1:
                causa = exc_info[1]
        actual = causa
    return False


def download_mp3(url, formato='mp3'):
    # YouTube devuelve 403 intermitente al descargar el audio del cliente
    # visionos por defecto; reintentar con un cliente fijo evita ese formato.
    error_msg = ""
    token = uuid.uuid4().hex[:8]
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

    for player_client in CLIENTES_REINTENTO:
        try:
            # Configuración general
            yt_opts = {
                'verbose': True,
                # El progreso (% y \r) llena la salida del contenedor en cada descarga
                'noprogress': True,
                'noplaylist': True,
                'outtmpl': str(DOWNLOADS_DIR / f'%(title)s_%(id)s_{token}.%(ext)s'),
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.5',
                    'Accept-Encoding': 'gzip, deflate',
                    'DNT': '1',
                    'Connection': 'keep-alive',
                    'Upgrade-Insecure-Requests': '1',
                    'Sec-Fetch-Dest': 'document',
                    'Sec-Fetch-Mode': 'navigate',
                    'Sec-Fetch-Site': 'none',
                    'Sec-Fetch-User': '?1',
                    'Cache-Control': 'max-age=0',
                },
                'extractor_retries': 3,
                'fragment_retries': 3,
                # No fijar 'player_client' en el intento normal: el cliente
                # android solo devuelve formatos SABR sin URL (solo
                # storyboards) y yt-dlp falla con "Requested format is not
                # available". Solo se fuerza como reintento tras un 403.
            }
            if RUTA_COOKIES.is_file():
                yt_opts['cookiefile'] = str(RUTA_COOKIES)
            if player_client:
                yt_opts['extractor_args'] = {'youtube': {'player_client': player_client}}

            # Si el formato es MP3 (descargar solo audio)
            if formato.lower() == "mp3":
                yt_opts.update({
                    'format': 'bestaudio/best',
                    'writethumbnail': True,
                    'embed_thumbnail': True,
                    'postprocessors': [
                        {
                            'key': 'FFmpegExtractAudio',
                            'preferredcodec': 'mp3',
                            'preferredquality': '192',
                        },
                        {
                            'key': 'EmbedThumbnail',
                        },
                    ],
                })

            # Si el formato es MP4 (descargar video + audio)
            elif formato.lower() == "mp4":
                yt_opts.update({
                    'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best',
                    'merge_output_format': 'mp4',
                })

            ydl = yt_dlp.YoutubeDL(yt_opts)
            info_dict = ydl.extract_info(url, download=True)

            file_path = ydl.prepare_filename(info_dict)

            if info_dict.get('requested_downloads'):
                downloaded = info_dict['requested_downloads']
                if downloaded and len(downloaded) > 0:
                    filepath = downloaded[0].get('filepath')
                    if filepath:
                        file_path = filepath

            file_path = renombrar_archivo(file_path)
            return file_path

        except Exception as e:
            error_msg = str(e)
            if not _es_error_403(e):
                break

    error_lower = error_msg.lower()
    if "not a bot" in error_lower:
        return (
            "Error: YouTube ha bloqueado la descarga por verificación de bot. "
            "Añade cookies válidas en app/config/cookies.txt (ver doc/configuracion.md) "
            "o inténtalo desde otra red."
        )
    if "confirm your age" in error_lower:
        return "Error: Este video requiere autenticación (iniciar sesión en YouTube). El programa actualmente no está preparado para manejar videos con restricción por edad."
    print(error_msg)
    return f"Error: No se pudo obtener la información del video. Detalles: {error_msg}"
