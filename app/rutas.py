import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DOWNLOADS_DIR = BASE_DIR / "downloads"
LOGS_DIR = Path(os.environ.get("LOG_DIR") or str(BASE_DIR / "logs"))
CONFIG_DIR = BASE_DIR / "config"
