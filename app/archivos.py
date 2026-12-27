import os
import re
import time

from rutas import DOWNLOADS_DIR

EXTENSIONES_BORRABLES = ('.mp3', '.mp4', '.webm', '.m4a', '.mkv', '.opus', '.ogg', '.wav', '.flac')


def borrar_archivos(nombre=None):
    if nombre == None:  # -- Se borran los archivos creados después de dos horas
        tiempo_actual = time.time()
        limite_tiempo = tiempo_actual - 7200
        downloads_dir = str(DOWNLOADS_DIR)
        if os.path.exists(downloads_dir):
            for file in os.listdir(downloads_dir):
                if '.part' in file or file.endswith('.ytdl'):
                    continue
                if os.path.splitext(file)[1].lower() not in EXTENSIONES_BORRABLES:
                    continue
                file_path = os.path.join(downloads_dir, file)
                try:
                    if os.path.isfile(file_path):
                        tiempo_creacion = os.path.getctime(file_path)
                        if limite_tiempo > tiempo_creacion:
                            os.remove(file_path)
                            print(f"Borrado archivo max 2 horas: {file_path}")
                except Exception as e:
                    print(f"No se pudo borrar el archivo {file_path}: {e}")
    else:
        try:
            if os.path.isfile(nombre):
                os.remove(nombre)
        except Exception as e:
            print(f"No se pudo borrar el archivo {nombre}: {e}")


def renombrar_archivo(original_path):
    carpeta, nombre = os.path.split(original_path)
    nuevo_path = os.path.join(carpeta, re.sub(r'[:*?"<>|~#¬｜ &]', '_', nombre))
    if original_path != nuevo_path:
        os.rename(original_path, nuevo_path)
    return nuevo_path
