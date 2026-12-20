"""Regresiones mínimas de app.py: errores no-AJAX y session_id."""
import os
import sys
import tempfile
import unittest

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

    def tearDown(self):
        web.cola_descargas.agregar = self._agregar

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
        self.assertIn("Solo se aceptan URLs de YouTube", r.get_data(as_text=True))

    def test_session_id_unico_y_sin_ip(self):
        headers = {"X-Requested-With": "XMLHttpRequest"}
        data = {"url": "https://www.youtube.com/watch?v=x", "formato": "mp3"}
        a = self.client.post("/", data=data, headers=headers).get_json()["session_id"]
        b = self.client.post("/", data=data, headers=headers).get_json()["session_id"]
        self.assertNotEqual(a, b)
        self.assertNotIn("127.0.0.1", a)


if __name__ == "__main__":
    unittest.main()
