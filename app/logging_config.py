import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path


def configurar_logger(nombre, ruta_log, formato, level=logging.INFO, consola=False, rotar=True):
    """Configura un logger de archivo con fallback a /tmp."""
    logger = logging.getLogger(nombre)
    logger.setLevel(level)
    if logger.handlers:
        return logger

    formatter = logging.Formatter(formato, datefmt="%Y-%m-%d %H:%M:%S")
    handler = None

    def crear_handler(ruta):
        if rotar:
            return TimedRotatingFileHandler(
                ruta, when="midnight", interval=1, backupCount=7, encoding="utf-8"
            )
        return logging.FileHandler(ruta, encoding="utf-8")

    try:
        Path(ruta_log).parent.mkdir(parents=True, exist_ok=True)
        handler = crear_handler(ruta_log)
    except OSError:
        try:
            handler = crear_handler(f"/tmp/{Path(ruta_log).name}")
        except OSError:
            handler = logging.StreamHandler()

    handler.setLevel(level)
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    if consola:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    return logger
