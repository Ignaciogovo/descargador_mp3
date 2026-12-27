"""Regresiones de gestion_download.py: reintento de 403 con otro cliente."""

import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
)
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests")
)

from stubs import instalar_stubs

instalar_stubs()

import archivos as arch  # noqa: E402
import gestion_download as gd  # noqa: E402
import rutas  # noqa: E402

if not hasattr(gd.yt_dlp, "YoutubeDL"):
    gd.yt_dlp.YoutubeDL = None


class _YoutubeDLFalso:
    def __init__(self, opts, resultado):
        self.opts = opts
        self.resultado = resultado

    def extract_info(self, url, download=True):
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado

    def prepare_filename(self, info_dict):
        return info_dict["requested_downloads"][0]["filepath"]


class TestDescargaReintento(unittest.TestCase):
    def _info(self, filepath="downloads/video.mp4"):
        return {"requested_downloads": [{"filepath": filepath}]}

    def test_reintenta_403_con_cliente_visionos(self):
        opciones = []
        resultados = [
            Exception("ERROR: unable to download video data: HTTP Error 403: Forbidden"),
            self._info(),
        ]

        def crear_ydl(opts):
            opciones.append(opts)
            return _YoutubeDLFalso(opts, resultados[len(opciones) - 1])

        with mock.patch.object(gd.yt_dlp, "YoutubeDL", side_effect=crear_ydl):
            ruta = gd.download_mp3("https://www.youtube.com/watch?v=x", "mp4")

        self.assertEqual(ruta, "downloads/video.mp4")
        self.assertEqual(len(opciones), 2)
        self.assertNotIn("extractor_args", opciones[0])
        self.assertEqual(
            opciones[1]["extractor_args"],
            {"youtube": {"player_client": ["visionos"]}},
        )

    def test_segundo_403_prueba_tv_samsung(self):
        opciones = []
        resultados = [
            Exception("HTTP Error 403: Forbidden"),
            Exception("HTTP Error 403: Forbidden"),
            self._info(),
        ]

        def crear_ydl(opts):
            opciones.append(opts)
            return _YoutubeDLFalso(opts, resultados[len(opciones) - 1])

        with mock.patch.object(gd.yt_dlp, "YoutubeDL", side_effect=crear_ydl):
            ruta = gd.download_mp3("https://www.youtube.com/watch?v=x", "mp3")

        self.assertEqual(ruta, "downloads/video.mp4")
        self.assertEqual(len(opciones), 3)
        self.assertEqual(
            opciones[2]["extractor_args"],
            {"youtube": {"player_client": ["tv_samsung"]}},
        )

    def test_outtmpl_absoluto_y_unico_por_peticion(self):
        opciones = []

        def crear_ydl(opts):
            opciones.append(opts)
            return _YoutubeDLFalso(opts, self._info())
        with mock.patch.object(gd.yt_dlp, "YoutubeDL", side_effect=crear_ydl):
            gd.download_mp3("https://www.youtube.com/watch?v=x", "mp3")
            gd.download_mp3("https://www.youtube.com/watch?v=x", "mp3")

        outtmpl_1 = opciones[0]["outtmpl"]
        outtmpl_2 = opciones[1]["outtmpl"]
        self.assertTrue(os.path.isabs(outtmpl_1))
        self.assertEqual(os.path.dirname(outtmpl_1), str(rutas.DOWNLOADS_DIR))
        self.assertIn("%(id)s", outtmpl_1)
        self.assertNotEqual(outtmpl_1, outtmpl_2)

    def test_borrar_archivos_usa_carpeta_absoluta(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            archivo_viejo = Path(tmp) / "viejo.mp3"
            archivo_nuevo = Path(tmp) / "nuevo.mp3"
            archivo_parcial = Path(tmp) / "descarga.mp3.part"
            archivo_viejo.write_text("viejo", encoding="utf-8")
            archivo_nuevo.write_text("nuevo", encoding="utf-8")
            archivo_parcial.write_text("parcial", encoding="utf-8")
            with mock.patch.object(arch, "DOWNLOADS_DIR", Path(tmp)), \
                    mock.patch.object(
                        arch.os.path, "getctime",
                        side_effect=lambda p: 0 if p.endswith(("viejo.mp3", ".part")) else 9e12,
                    ):
                arch.borrar_archivos()
            self.assertFalse(archivo_viejo.exists())
            self.assertTrue(archivo_nuevo.exists())
            self.assertTrue(archivo_parcial.exists())

    def test_renombrar_solo_cambia_el_nombre(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            carpeta = os.path.join(tmp, "Mis Proyectos")
            os.mkdir(carpeta)
            original = os.path.join(carpeta, "Rock & Roll.mp3")
            Path(original).write_text("x", encoding="utf-8")

            nuevo = arch.renombrar_archivo(original)

            self.assertEqual(nuevo, os.path.join(carpeta, "Rock___Roll.mp3"))
            self.assertTrue(os.path.isfile(nuevo))

    def test_reintenta_403_por_estado_aunque_cambie_el_texto(self):
        class Error403(Exception):
            status = 403

        opciones = []
        resultados = [
            Error403("un error distinto"),
            self._info(),
        ]

        def crear_ydl(opts):
            opciones.append(opts)
            return _YoutubeDLFalso(opts, resultados[len(opciones) - 1])

        with mock.patch.object(gd.yt_dlp, "YoutubeDL", side_effect=crear_ydl):
            ruta = gd.download_mp3("https://www.youtube.com/watch?v=x", "mp4")

        self.assertEqual(ruta, "downloads/video.mp4")
        self.assertEqual(len(opciones), 2)
        self.assertEqual(gd.CLIENTES_REINTENTO, (None, ["visionos"], ["tv_samsung"]))

    def test_error_que_no_es_403_no_reintenta(self):
        opciones = []

        def crear_ydl(opts):
            opciones.append(opts)
            return _YoutubeDLFalso(opts, Exception("Video unavailable"))

        with mock.patch.object(gd.yt_dlp, "YoutubeDL", side_effect=crear_ydl):
            resultado = gd.download_mp3("https://www.youtube.com/watch?v=x", "mp3")

        self.assertEqual(len(opciones), 1)
        self.assertTrue(resultado.startswith("Error:"))

    def test_error_bot_no_se_confunde_con_restriccion_por_edad(self):
        error_bot = Exception(
            "ERROR: [youtube] x: Sign in to confirm you're not a bot. "
            "Use --cookies-from-browser or --cookies for the authentication."
        )
        with mock.patch.object(
            gd.yt_dlp, "YoutubeDL", return_value=_YoutubeDLFalso({}, error_bot)
        ):
            resultado = gd.download_mp3("https://www.youtube.com/watch?v=x", "mp3")

        self.assertIn("bot", resultado)
        self.assertNotIn("restricción por edad", resultado)

    def test_error_de_edad_mantiene_su_mensaje(self):
        error_edad = Exception(
            "ERROR: [youtube] x: Sign in to confirm your age. "
            "Use --cookies-from-browser or --cookies for the authentication."
        )
        with mock.patch.object(
            gd.yt_dlp, "YoutubeDL", return_value=_YoutubeDLFalso({}, error_edad)
        ):
            resultado = gd.download_mp3("https://www.youtube.com/watch?v=x", "mp3")

        self.assertIn("restricción por edad", resultado)

    def test_usa_cookiefile_si_existe_archivo_de_cookies(self):
        import tempfile
        from pathlib import Path

        opciones = []

        def crear_ydl(opts):
            opciones.append(opts)
            return _YoutubeDLFalso(opts, self._info())

        with tempfile.TemporaryDirectory() as tmp:
            cookies = Path(tmp) / "cookies.txt"
            cookies.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
            with mock.patch.object(gd, "RUTA_COOKIES", cookies), \
                    mock.patch.object(gd.yt_dlp, "YoutubeDL", side_effect=crear_ydl):
                gd.download_mp3("https://www.youtube.com/watch?v=x", "mp3")

        self.assertEqual(opciones[0]["cookiefile"], str(cookies))

    def test_sin_archivo_de_cookies_no_pasa_cookiefile(self):
        import tempfile
        from pathlib import Path

        opciones = []

        def crear_ydl(opts):
            opciones.append(opts)
            return _YoutubeDLFalso(opts, self._info())

        with tempfile.TemporaryDirectory() as tmp:
            cookies = Path(tmp) / "no_existe.txt"
            with mock.patch.object(gd, "RUTA_COOKIES", cookies), \
                    mock.patch.object(gd.yt_dlp, "YoutubeDL", side_effect=crear_ydl):
                gd.download_mp3("https://www.youtube.com/watch?v=x", "mp3")

        self.assertNotIn("cookiefile", opciones[0])


if __name__ == "__main__":
    unittest.main()
