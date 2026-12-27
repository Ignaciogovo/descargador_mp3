import logging
import multiprocessing
import os

from logging_config import configurar_logger
from rutas import LOGS_DIR


def setup_logger(name='cola'):
    """Configura un logger que escribe en archivo y consola.

    Un archivo por proceso: web y Telegram escriben la cola desde procesos
    distintos y rotar el mismo archivo desde los dos pierde líneas.
    """
    log_dir = os.environ.get('LOG_DIR') or str(LOGS_DIR)
    proceso = multiprocessing.current_process().name.lower()
    log_file = os.path.join(log_dir, f'cola_descargas_{proceso}.log')
    return configurar_logger(
        name,
        log_file,
        '%(asctime)s | %(levelname)-8s | [%(colatype)s] | %(message)s',
        level=logging.DEBUG,
        consola=True,
        rotar=True,
    )

cola_logger = setup_logger('cola')


def log_agregar(user_id, url, formato, posicion, nombre_cola="cola"):
    """Log cuando se agrega una descarga a la cola"""
    extra = {'colatype': nombre_cola}
    cola_logger.info(
        f"AGREGAR | user_id={user_id} | url={url[:50]}... | formato={formato} | posicion={posicion}",
        extra=extra
    )


def log_procesar(user_id, url, nombre_cola="cola"):
    """Log cuando el worker empieza a procesar"""
    extra = {'colatype': nombre_cola}
    cola_logger.info(
        f"PROCESAR | user_id={user_id} | url={url[:50]}...",
        extra=extra
    )


def log_completar(user_id, archivo, nombre_cola="cola"):
    """Log cuando se completa una descarga"""
    extra = {'colatype': nombre_cola}
    if archivo and not archivo.startswith("Error:"):
        cola_logger.info(
            f"COMPLETAR | user_id={user_id} | archivo={archivo}",
            extra=extra
        )
    else:
        cola_logger.error(
            f"ERROR | user_id={user_id} | archivo={archivo}",
            extra=extra
        )


def log_obtener_posicion(user_id, posicion, nombre_cola="cola"):
    """Log cuando se consulta la posición"""
    extra = {'colatype': nombre_cola}
    cola_logger.debug(
        f"POSICION | user_id={user_id} | posicion={posicion}",
        extra=extra
    )


def log_cola_vacia(nombre_cola="cola"):
    """Log cuando la cola queda vacía"""
    extra = {'colatype': nombre_cola}
    cola_logger.info("COLA_VACIA | El worker se detiene", extra=extra)


def log_avance_cola(user_id, posicion_anterior, posicion_nueva, nombre_cola="cola"):
    """Log cuando una descarga avanza en la cola"""
    extra = {'colatype': nombre_cola}
    cola_logger.info(
        f"AVANCE_COLA | user_id={user_id} | de={posicion_anterior} a={posicion_nueva}",
        extra=extra
    )
