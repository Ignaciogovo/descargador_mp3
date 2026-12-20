"""Pruebas de validación compartida de URLs de YouTube (app/urls.py)."""

import os
import sys
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

from urls import (  # noqa: E402
    es_url_youtube,
    es_video_id_valido,
    extraer_video_id,
)

VIDEO_ID = "dQw4w9WgXcQ"


class TestUrls(unittest.TestCase):
    def test_urls_youtube_validas(self):
        urls = [
            f"https://www.youtube.com/watch?v={VIDEO_ID}",
            f"https://m.youtube.com/watch?v={VIDEO_ID}&t=10s",
            f"https://youtu.be/{VIDEO_ID}?t=1",
            f"https://www.youtube.com/shorts/{VIDEO_ID}",
            f"https://www.youtube.com/embed/{VIDEO_ID}",
            f"https://www.youtube-nocookie.com/embed/{VIDEO_ID}",
            f"https://www.youtube.com/live/{VIDEO_ID}",
            f"http://youtube.com/watch?v={VIDEO_ID}",
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertTrue(es_url_youtube(url))
                self.assertEqual(extraer_video_id(url), VIDEO_ID)

    def test_urls_no_youtube_rechazadas(self):
        urls = [
            "https://example.com/algo",
            "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ",
            "https://notyoutube.com/watch?v=dQw4w9WgXcQ",
            "ftp://youtube.com/watch?v=dQw4w9WgXcQ",
            "javascript:alert(1)",
            "no-es-una-url",
            "",
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertFalse(es_url_youtube(url))
                self.assertIsNone(extraer_video_id(url))

    def test_playlist_sin_video_no_tiene_id(self):
        url = "https://www.youtube.com/playlist?list=PL1234567890"
        self.assertTrue(es_url_youtube(url))
        self.assertIsNone(extraer_video_id(url))

    def test_ids_invalidos(self):
        self.assertFalse(es_video_id_valido("corto"))
        self.assertFalse(es_video_id_valido("dQw4w9WgXcQextra"))
        self.assertFalse(es_video_id_valido("dQw4w9WgXc!"))
        self.assertFalse(es_video_id_valido(None))
        url = "https://www.youtube.com/watch?v=corto"
        self.assertIsNone(extraer_video_id(url))


if __name__ == "__main__":
    unittest.main()
