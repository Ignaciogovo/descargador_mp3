import os
import queue
import threading
from dotenv import load_dotenv
from gestion_download import download_mp3
from cola_logs import log_agregar, log_procesar, log_completar, log_obtener_posicion, log_cola_vacia, log_avance_cola
from rutas import BASE_DIR

load_dotenv(BASE_DIR / '.env')

MAX_COLA = int(os.environ.get('MAX_COLA_DESCARGAS', 50))


class SolicitudDescarga:
    def __init__(self, user_id, url, formato, callback=None):
        self.user_id = user_id
        self.url = url
        self.formato = formato
        self.callback = callback
        self.resultado = None
        self.evento_listo = threading.Event()
        self.estado_callback = None
        self.posicion = None


class ColaDescargas:
    def __init__(self, nombre_cola="cola"):
        self.cola = queue.Queue()
        self.solicitudes = {}
        self.lock = threading.Lock()
        self.worker_activo = False
        self.worker_thread = None
        # True mientras el worker está descargando una solicitud (ya fuera
        # de la cola). La posición de una solicitud nueva es el número de
        # solicitudes que tiene delante: las que esperan más la que se
        # está procesando, si la hay.
        self.procesando = False
        self.nombre_cola = nombre_cola

    def obtener_posicion(self, user_id):
        with self.lock:
            for sol in self.cola.queue:
                if sol.user_id == user_id:
                    log_obtener_posicion(user_id, sol.posicion, self.nombre_cola)
                    return sol.posicion
            
            if user_id in self.solicitudes:
                posicion = self.solicitudes[user_id].posicion
                log_obtener_posicion(user_id, posicion, self.nombre_cola)
                return posicion
            
            log_obtener_posicion(user_id, -1, self.nombre_cola)
            return -1

    def agregar(self, user_id, url, formato, callback=None, estado_callback=None):
        solicitud = SolicitudDescarga(user_id, url, formato, callback)
        solicitud.estado_callback = estado_callback

        with self.lock:
            solicitudes_activas = self.cola.qsize() + (1 if self.procesando else 0)

            if solicitudes_activas >= MAX_COLA:
                log_agregar(user_id, url, formato, -1, self.nombre_cola)
                return False, "La cola está llena. Intenta más tarde."

            # Posición = solicitudes por delante (en espera + en proceso).
            posicion = solicitudes_activas
            solicitud.posicion = posicion
            self.solicitudes[user_id] = solicitud
            self.cola.put(solicitud)

            # Arrancar el worker dentro del lock: si se hiciera fuera, una
            # solicitud podría quedarse en cola sin worker que la procese.
            if not self.worker_activo:
                self.worker_activo = True
                self.worker_thread = threading.Thread(target=self._worker, daemon=True)
                self.worker_thread.start()

        log_agregar(user_id, url, formato, posicion, self.nombre_cola)

        return True, posicion

    def _worker(self):
        while True:
            with self.lock:
                if self.cola.empty():
                    self.worker_activo = False
                    self.procesando = False
                    log_cola_vacia(self.nombre_cola)
                    return
                # Solo se saca de la cola la solicitud que se va a procesar.
                # Antes se vaciaba la cola entera en este punto y las
                # solicitudes en espera se perdían: nunca se descargaban y
                # quedaban "en cola" para siempre en la web y en Telegram.
                solicitud = self.cola.get()
                solicitud.posicion = 0
                self.procesando = True

            log_procesar(solicitud.user_id, solicitud.url, self.nombre_cola)

            try:
                archivo = download_mp3(solicitud.url, solicitud.formato)
            except Exception as e:
                archivo = f"Error: {str(e)}"

            log_completar(solicitud.user_id, archivo, self.nombre_cola)

            # Resultado disponible para esperar_resultado() y limpieza del
            # registro: sin esto, self.solicitudes crecía sin límite.
            solicitud.resultado = archivo
            solicitud.evento_listo.set()

            if solicitud.estado_callback:
                try:
                    solicitud.estado_callback("completado", archivo=archivo)
                except Exception as e:
                    print(f"[{self.nombre_cola}] Error en estado_callback completado: {e}")

            # Al terminar, las que esperan avanzan una posición.
            with self.lock:
                self.procesando = False
                if self.solicitudes.get(solicitud.user_id) is solicitud:
                    del self.solicitudes[solicitud.user_id]
                en_espera = list(self.cola.queue)
                for sol in en_espera:
                    posicion_anterior = sol.posicion
                    sol.posicion = max(0, posicion_anterior - 1)
                    log_avance_cola(sol.user_id, posicion_anterior, sol.posicion, self.nombre_cola)

            for sol in en_espera:
                if sol.estado_callback:
                    try:
                        sol.estado_callback("avance_cola", posicion=sol.posicion)
                    except Exception as e:
                        print(f"[{self.nombre_cola}] Error en estado_callback avance_cola: {e}")

    def esperar_resultado(self, user_id, timeout=600):
        with self.lock:
            if user_id not in self.solicitudes:
                return None
            solicitud = self.solicitudes[user_id]
        
        solicitud.evento_listo.wait(timeout=timeout)
        return solicitud.resultado


cola_descargas = ColaDescargas(nombre_cola="cola")
