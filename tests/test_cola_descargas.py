"""Pruebas de la cola de descargas (app/cola_descargas.py).

Se ejecutan sin red ni dependencias pesadas: download_mp3 se sustituye por
una función falsa y, si yt-dlp/dotenv no están instalados, se registran
sustitutos mínimos antes de importar el módulo.

Ejecutar desde la raíz del repo:
    python -m unittest discover -s tests -v
(también funciona con pytest).
"""

import os
import sys
import tempfile
import threading
import time
import types
import unittest

os.environ.setdefault("LOG_DIR", tempfile.mkdtemp(prefix="cola_logs_"))
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
)
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests")
)

from stubs import instalar_stubs

instalar_stubs()

import cola_descargas as cd


def esperar_hasta(condicion, timeout=5.0):
    limite = time.time() + timeout
    while time.time() < limite:
        if condicion():
            return True
        time.sleep(0.02)
    return condicion()


class TestColaDescargas(unittest.TestCase):
    def setUp(self):
        self.cola = cd.ColaDescargas(nombre_cola="test")
        self.procesadas = []
        self.completadas = []
        self._download_original = cd.download_mp3
        self._max_cola_original = cd.MAX_COLA

    def tearDown(self):
        cd.download_mp3 = self._download_original
        cd.MAX_COLA = self._max_cola_original

    def _callback(self, user_id):
        def cb(estado, **kwargs):
            if estado == "completado":
                self.completadas.append((user_id, kwargs.get("archivo")))

        return cb

    def test_todas_las_solicitudes_en_cola_se_procesan_en_orden(self):
        # Regresión: el worker vaciaba la cola entera al coger la primera
        # solicitud y la tercera en adelante nunca se descargaba.
        def fake_download(url, formato="mp3"):
            time.sleep(0.1)
            self.procesadas.append(url)
            return f"downloads/{url}.mp3"

        cd.download_mp3 = fake_download

        posiciones = []
        for i in range(3):
            ok, posicion = self.cola.agregar(
                f"u{i}", f"url{i}", "mp3", estado_callback=self._callback(f"u{i}")
            )
            self.assertTrue(ok)
            posiciones.append(posicion)
        self.assertEqual(posiciones, [0, 1, 2])

        self.assertTrue(esperar_hasta(lambda: len(self.completadas) == 3))
        self.assertEqual(self.procesadas, ["url0", "url1", "url2"])
        self.assertEqual(
            [archivo for _, archivo in self.completadas],
            ["downloads/url0.mp3", "downloads/url1.mp3", "downloads/url2.mp3"],
        )
        # Sin fugas: el registro de solicitudes queda vacío al terminar.
        self.assertTrue(esperar_hasta(lambda: self.cola.solicitudes == {}))
        self.assertEqual(self.cola.obtener_posicion("u2"), -1)

    def test_nueva_solicitud_tras_vaciarse_la_cola(self):
        cd.download_mp3 = lambda url, formato="mp3": f"downloads/{url}.mp3"

        ok, posicion = self.cola.agregar(
            "u0", "url0", "mp3", estado_callback=self._callback("u0")
        )
        self.assertEqual((ok, posicion), (True, 0))
        self.assertTrue(esperar_hasta(lambda: len(self.completadas) == 1))
        self.assertTrue(esperar_hasta(lambda: not self.cola.worker_activo))

        # El worker se había detenido: debe rearrancar y la posición
        # vuelve a empezar en 0.
        ok, posicion = self.cola.agregar(
            "u1", "url1", "mp3", estado_callback=self._callback("u1")
        )
        self.assertEqual((ok, posicion), (True, 0))
        self.assertTrue(esperar_hasta(lambda: len(self.completadas) == 2))

    def test_error_en_una_descarga_no_bloquea_las_siguientes(self):
        def fake_download(url, formato="mp3"):
            if url == "url_mala":
                raise RuntimeError("fallo simulado")
            return f"downloads/{url}.mp3"

        cd.download_mp3 = fake_download

        self.cola.agregar("u0", "url_mala", "mp3", estado_callback=self._callback("u0"))
        self.cola.agregar("u1", "url1", "mp3", estado_callback=self._callback("u1"))

        self.assertTrue(esperar_hasta(lambda: len(self.completadas) == 2))
        self.assertTrue(self.completadas[0][1].startswith("Error:"))
        self.assertEqual(self.completadas[1][1], "downloads/url1.mp3")

    def test_mismo_usuario_puede_encolar_dos_solicitudes(self):
        bloqueo = threading.Event()
        completadas = []

        def fake_download(url, formato="mp3"):
            if url == "url0":
                bloqueo.wait(timeout=5)
            return f"downloads/{url}.mp3"

        def callback(estado, **kwargs):
            if estado == "completado":
                completadas.append(kwargs.get("archivo"))

        cd.download_mp3 = fake_download
        self.assertEqual(
            self.cola.agregar("u0", "url0", "mp3", estado_callback=callback), (True, 0)
        )
        self.assertEqual(
            self.cola.agregar("u0", "url1", "mp3", estado_callback=callback), (True, 1)
        )
        self.assertEqual(len(self.cola.solicitudes), 2)

        bloqueo.set()
        self.assertTrue(esperar_hasta(lambda: len(completadas) == 2))
        self.assertEqual(
            sorted(completadas), ["downloads/url0.mp3", "downloads/url1.mp3"]
        )
        self.assertTrue(esperar_hasta(lambda: self.cola.solicitudes == {}))

    def test_cola_llena_rechaza_y_notifica_completado(self):
        cd.MAX_COLA = 2
        bloqueo = threading.Event()
        completado = threading.Event()
        completadas = []

        def fake_download(url, formato="mp3"):
            bloqueo.wait(timeout=5)
            return f"downloads/{url}.mp3"

        def callback(estado, **kwargs):
            if estado == "completado":
                completadas.append(kwargs.get("archivo"))
                completado.set()

        cd.download_mp3 = fake_download

        self.assertEqual(self.cola.agregar("u0", "url0", "mp3", estado_callback=callback), (True, 0))
        self.assertEqual(self.cola.agregar("u1", "url1", "mp3"), (True, 1))
        ok, mensaje = self.cola.agregar("u2", "url2", "mp3")
        self.assertFalse(ok)
        self.assertIn("cola está llena", mensaje)
        self.assertEqual(self.cola.obtener_posicion("u1"), 1)

        bloqueo.set()
        self.assertTrue(completado.wait(timeout=5))
        self.assertEqual(completadas, ["downloads/url0.mp3"])
        self.assertTrue(esperar_hasta(lambda: self.cola.solicitudes == {}))


if __name__ == "__main__":
    unittest.main()
