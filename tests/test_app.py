"""Regresiones mínimas de app.py: errores no-AJAX y session_id."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("LOG_DIR", tempfile.mkdtemp(prefix="app_logs_"))
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
)

import app as web


class TestAppWeb(unittest.TestCase):
    def setUp(self):
        self.client = web.app.test_client()
        self._agregar = web.cola_descargas.agregar
        web.cola_descargas.agregar = lambda *a, **k: (True, 0)  # sin red
        web.estados_descarga.clear()

    def tearDown(self):
        web.cola_descargas.agregar = self._agregar
        web.estados_descarga.clear()

    def test_formato_invalido_no_ajax_devuelve_400(self):
        r = self.client.post(
            "/", data={"url": "https://www.youtube.com/watch?v=x", "formato": "avi"}
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("Formato no válido", r.get_data(as_text=True))

    def test_url_no_youtube_rechazada(self):
        r = self.client.post(
            "/", data={"url": "https://example.com/algo", "formato": "mp3"}
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("Solo se aceptan enlaces a vídeos de YouTube", r.get_data(as_text=True))

    def test_playlist_y_canal_rechazados(self):
        for url in (
            "https://www.youtube.com/playlist?list=PL1234567890",
            "https://www.youtube.com/@canal",
        ):
            with self.subTest(url=url):
                r = self.client.post("/", data={"url": url, "formato": "mp3"})
                self.assertEqual(r.status_code, 400)
                self.assertIn("no listas ni canales", r.get_data(as_text=True))

    def test_descargar_rechaza_rutas_fuera_de_downloads(self):
        for archivo in ("../.env", "/etc/passwd", "downloads/no_existe.mp3"):
            with self.subTest(archivo=archivo):
                r = self.client.get("/descargar", query_string={"archivo": archivo})
                self.assertEqual(r.status_code, 404)

    def test_purga_estado_terminado_antiguo(self):
        web.estados_descarga["viejo"] = {
            "estado": "completado",
            "posicion": 0,
            "archivo": "downloads/x.mp3",
            "creado": time.time() - 3 * 60 * 60,
        }
        r = self.client.get("/estado_descarga?session_id=viejo")
        self.assertEqual(r.get_json()["estado"], "desconocido")
        self.assertNotIn("viejo", web.estados_descarga)

    def test_purga_estado_activo_muy_antiguo(self):
        web.estados_descarga["activo_viejo"] = {
            "estado": "en_cola",
            "posicion": 1,
            "archivo": None,
            "creado": time.time() - 7 * 60 * 60,
        }
        r = self.client.get("/estado_descarga?session_id=activo_viejo")
        self.assertEqual(r.get_json()["estado"], "desconocido")
        self.assertNotIn("activo_viejo", web.estados_descarga)

    def test_conserva_estado_reciente_y_purga_en_post(self):
        ahora = time.time()
        web.estados_descarga["reciente"] = {
            "estado": "en_cola",
            "posicion": 1,
            "archivo": None,
            "creado": ahora,
        }
        web.estados_descarga["viejo"] = {
            "estado": "completado",
            "posicion": 0,
            "archivo": "downloads/x.mp3",
            "creado": ahora - 3 * 60 * 60,
        }
        with mock.patch.object(
            web.cola_descargas, "obtener_posicion", return_value=1
        ):
            r = self.client.get("/estado_descarga?session_id=reciente")
        self.assertEqual(r.get_json()["estado"], "en_cola")
        self.assertIn("reciente", web.estados_descarga)

        self.client.post(
            "/", data={"url": "https://www.youtube.com/watch?v=x", "formato": "avi"}
        )
        self.assertNotIn("viejo", web.estados_descarga)
        self.assertIn("reciente", web.estados_descarga)

    def test_estado_descarga_descargando(self):
        web.estados_descarga["s"] = {
            "estado": "en_cola",
            "posicion": 0,
            "archivo": None,
            "creado": time.time(),
        }
        with mock.patch.object(
            web.cola_descargas, "obtener_posicion", return_value=0
        ):
            r = self.client.get("/estado_descarga?session_id=s")
        data = r.get_json()
        self.assertEqual(data["estado"], "descargando")
        self.assertEqual(data["posicion"], 0)

    def test_estado_descarga_en_cola(self):
        web.estados_descarga["s"] = {
            "estado": "en_cola",
            "posicion": 0,
            "archivo": None,
            "creado": time.time(),
        }
        with mock.patch.object(
            web.cola_descargas, "obtener_posicion", return_value=2
        ):
            r = self.client.get("/estado_descarga?session_id=s")
        data = r.get_json()
        self.assertEqual(data["estado"], "en_cola")
        self.assertEqual(data["posicion"], 2)

    def test_estado_descarga_completado_con_enlace(self):
        web.estados_descarga["s"] = {
            "estado": "en_cola",
            "posicion": 0,
            "archivo": None,
            "creado": time.time(),
        }
        archivo_absoluto = os.path.join(str(web.BASE_DIR), "downloads", "video.mp3")
        web.estado_callback_web("completado", "s", archivo=archivo_absoluto)
        r = self.client.get("/estado_descarga?session_id=s")
        data = r.get_json()
        self.assertEqual(data["estado"], "completado")
        self.assertTrue(data["archivo"].startswith("/descargar?archivo="))
        self.assertNotIn("%2Fapp%2F", data["archivo"])
        self.assertNotIn("/app/downloads", data["archivo"])

    def test_cola_llena_ajax_devuelve_400(self):
        web.cola_descargas.agregar = lambda *a, **k: (False, "La cola está llena.")
        r = self.client.post(
            "/",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "formato": "mp3"},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("llena", r.get_json()["error"])

    def test_cola_llena_no_ajax_devuelve_400_con_mensaje(self):
        web.cola_descargas.agregar = lambda *a, **k: (False, "La cola está llena.")
        r = self.client.post(
            "/",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "formato": "mp3"},
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("llena", r.get_data(as_text=True))

    def test_estado_descarga_error_y_desconocido(self):
        web.estados_descarga["s"] = {
            "estado": "en_cola",
            "posicion": 0,
            "archivo": None,
            "creado": time.time(),
        }
        web.estado_callback_web("completado", "s", archivo="Error: fallo")
        r = self.client.get("/estado_descarga?session_id=s")
        data = r.get_json()
        self.assertEqual(data["estado"], "error")
        self.assertIn("Error: fallo", data["archivo"])

        with mock.patch.object(
            web.cola_descargas, "obtener_posicion", return_value=-1
        ):
            r = self.client.get("/estado_descarga?session_id=s")
        self.assertEqual(r.get_json()["estado"], "error")

        r = self.client.get("/estado_descarga?session_id=noexiste")
        self.assertEqual(r.get_json()["estado"], "desconocido")

    def test_estado_descarga_sin_posicion_es_desconocido(self):
        web.estados_descarga["s"] = {
            "estado": "en_cola",
            "posicion": 0,
            "archivo": None,
            "creado": time.time(),
        }
        with mock.patch.object(
            web.cola_descargas, "obtener_posicion", return_value=-1
        ):
            r = self.client.get("/estado_descarga?session_id=s")
        self.assertEqual(r.get_json()["estado"], "desconocido")

    def test_callback_web_ignora_estados_muertos(self):
        web.estados_descarga["s"] = {
            "estado": "en_cola",
            "posicion": 0,
            "archivo": None,
            "creado": time.time(),
        }
        web.estado_callback_web("avance_cola", "s", posicion=2)
        self.assertEqual(web.estados_descarga["s"]["estado"], "en_cola")

    def test_web_en_espanol_con_estetica_retro(self):
        r = self.client.get("/")
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('lang="es"', html)
        self.assertIn("fonts.googleapis.com/css?family=Press+Start+2P", html)
        self.assertIn("unpkg.com/nes.css/css/nes.css", html)
        self.assertIn("i.gifer.com/5Q0v.gif", html)

    def test_mostrar_carga_limpia_error_anterior(self):
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn(
            "document.getElementById('mensaje-error').style.display = 'none';", html
        )
        self.assertIn(
            "document.getElementById('mensaje-error').textContent = '';", html
        )

    def test_session_id_unico_y_sin_ip(self):
        headers = {"X-Requested-With": "XMLHttpRequest"}
        data = {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "formato": "mp3"}
        a = self.client.post("/", data=data, headers=headers).get_json()["session_id"]
        b = self.client.post("/", data=data, headers=headers).get_json()["session_id"]
        self.assertNotEqual(a, b)
        self.assertNotIn("127.0.0.1", a)


if __name__ == "__main__":
    unittest.main()
