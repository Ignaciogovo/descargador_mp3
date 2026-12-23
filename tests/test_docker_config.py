"""Comprobaciones estáticas de configuración Docker."""

import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


class TestDockerConfig(unittest.TestCase):
    def test_dockerignore_existe_y_excluye_datos_locales(self):
        contenido = (RAIZ / ".dockerignore").read_text(encoding="utf-8")
        lineas = {linea.strip() for linea in contenido.splitlines()}
        for esperado in (
            ".env",
            "app/.env",
            "app/downloads/",
            "app/logs/",
            "app/__pycache__/",
            "*.pyc",
            ".pytest_cache/",
            "app/config/usuarios_autorizados.txt",
        ):
            self.assertIn(esperado, lineas)

    def test_web_publicada_solo_en_localhost(self):
        compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn('127.0.0.1:5000:5000', compose)

    def test_compose_construye_imagen_local_sin_pull(self):
        compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("pull_policy: build", compose)

    def test_dockerfile_instala_requisitos_antes_del_codigo(self):
        dockerfile = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("COPY requirements.txt", dockerfile)
        self.assertLess(
            dockerfile.index("COPY requirements.txt"),
            dockerfile.index("COPY app/ /app"),
        )
        self.assertIn("pip install --no-cache-dir -r requirements.txt", dockerfile)
        requisitos = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("yt-dlp[default,deno]==", requisitos)

    def test_version_en_imagen_tag_y_changelog(self):
        version = (RAIZ / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        dockerfile = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("ARG APP_VERSION", dockerfile)
        self.assertIn('org.opencontainers.image.version="${APP_VERSION}"', dockerfile)
        self.assertIn("COPY VERSION /VERSION", dockerfile)
        compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("image: descargador_mp3:${APP_VERSION", compose)
        self.assertIn("APP_VERSION: ${APP_VERSION", compose)
        changelog = (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## [{version}]", changelog)


if __name__ == "__main__":
    unittest.main()
