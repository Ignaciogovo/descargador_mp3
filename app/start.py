#!/usr/bin/env python3
import os
import sys
import multiprocessing
import asyncio
import threading
import time

from rutas import BASE_DIR
from dotenv import load_dotenv
load_dotenv(BASE_DIR / '.env')
load_dotenv(BASE_DIR.parent / '.env')

MODO = os.environ.get('MODO', 'ambos').lower()

def leer_version():
    """Versión de VERSION: raíz del repo en local, /VERSION en la imagen."""
    try:
        return (BASE_DIR.parent / 'VERSION').read_text(encoding='utf-8').strip()
    except OSError:
        return 'desconocida'

def limpieza_periodica():
    from archivos import borrar_archivos
    while True:
        time.sleep(600)
        print("[LIMPIEZA] Borrando archivos antiguos...")
        borrar_archivos()

def proceso_flask():
    from app import app
    print("[FLASK] Iniciando servidor web...")
    app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)

def proceso_telegram():
    from telegram_bot import iniciar_bot
    print("[TELEGRAM] Iniciando bot...")
    asyncio.run(iniciar_bot())

def esperar_procesos(procesos, intervalo=1.0):
    """Espera hasta que un proceso hijo termine y lo devuelve."""
    if not procesos:
        return None
    while True:
        for proceso in procesos:
            if not proceso.is_alive():
                return proceso
        time.sleep(intervalo)


if __name__ == '__main__':
    os.chdir(BASE_DIR)
    multiprocessing.set_start_method('spawn', force=True)
    
    print(f"[MAIN] Versión {leer_version()}")
    print(f"[MAIN] Modo de ejecución: {MODO}")
    
    hilo_limpieza = threading.Thread(target=limpieza_periodica, daemon=True)
    hilo_limpieza.start()
    print("[MAIN] Hilo de limpieza iniciado")
    
    procesos = []
    
    if MODO in ('web', 'ambos'):
        p_flask = multiprocessing.Process(target=proceso_flask, name='flask')
        p_flask.start()
        procesos.append(p_flask)
        print("[MAIN] Servicio Flask iniciado")
    
    if MODO in ('telegram', 'ambos'):
        p_telegram = multiprocessing.Process(target=proceso_telegram, name='telegram')
        p_telegram.start()
        procesos.append(p_telegram)
        print("[MAIN] Servicio Telegram iniciado")
    
    if not procesos:
        print("[MAIN] ERROR: No hay servicios configurados. MODO debe ser: telegram, web o ambos")
        sys.exit(1)
    
    print("[MAIN] Todos los servicios iniciados")
    
    try:
        caido = esperar_procesos(procesos)
        if caido is not None:
            print(
                f"[MAIN] ERROR: el servicio {caido.name} terminó "
                f"(exitcode={caido.exitcode})"
            )
            for p in procesos:
                if p.is_alive():
                    p.terminate()
            for p in procesos:
                p.join(timeout=5)
            sys.exit(1)
    except KeyboardInterrupt:
        print("[MAIN] Apagando...")
        for p in procesos:
            if p.is_alive():
                p.terminate()
        sys.exit(0)
