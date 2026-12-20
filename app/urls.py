import re
from urllib.parse import parse_qs, urlparse

HOSTS_YOUTUBE = ('youtube.com', 'youtu.be', 'youtube-nocookie.com')
VIDEO_ID_PATTERN = re.compile(r'^[A-Za-z0-9_-]{11}$')


def _es_host_youtube(host):
    host = host.lower()
    return any(host == h or host.endswith('.' + h) for h in HOSTS_YOUTUBE)


def es_url_youtube(url):
    """True si la URL es http(s) y pertenece a un dominio de YouTube."""
    try:
        partes = urlparse(url)
    except (ValueError, TypeError, AttributeError):
        return False
    if partes.scheme not in ('http', 'https') or not partes.hostname:
        return False
    return _es_host_youtube(partes.hostname)


def extraer_video_id(url):
    """Devuelve el id de vídeo de 11 caracteres o None si no es válido."""
    try:
        partes = urlparse(url)
    except (ValueError, TypeError, AttributeError):
        return None
    if partes.scheme not in ('http', 'https') or not partes.hostname:
        return None
    host = partes.hostname.lower()
    if not _es_host_youtube(host):
        return None

    if host == 'youtu.be' or host.endswith('.youtu.be'):
        segmentos = [s for s in partes.path.split('/') if s]
        video_id = segmentos[0] if segmentos else None
    else:
        video_id = parse_qs(partes.query).get('v', [None])[0]
        if not video_id:
            segmentos = [s for s in partes.path.split('/') if s]
            if len(segmentos) >= 2 and segmentos[0] in ('shorts', 'embed', 'live'):
                video_id = segmentos[1]

    if video_id and es_video_id_valido(video_id):
        return video_id
    return None


def es_video_id_valido(video_id):
    """True si el id tiene el formato de un id de vídeo de YouTube."""
    return isinstance(video_id, str) and bool(VIDEO_ID_PATTERN.match(video_id))
