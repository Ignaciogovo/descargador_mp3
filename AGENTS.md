# AGENTS.md - Agentic Coding Guidelines

This document provides guidelines for agentic coding agents operating in this repository.

## Project Overview

Flask + Telegram bot application that downloads YouTube audio/video (MP3/MP4) with yt-dlp. It runs in Docker (or locally) with two independent processes (Flask and Telegram), a download queue per process, an in-memory download state, an `/admin` panel for Telegram access control, and automatic cleanup of downloads after 2 hours. Only YouTube URLs are accepted.

## Project Structure

```
/workspace/descargador_mp3/
├── app/                    # Código de la aplicación y datos locales
│   ├── start.py            # Entry point: launches Flask/Telegram processes and cleanup
│   ├── app.py              # Flask web application and /estado_descarga, /descargar
│   ├── telegram_bot.py     # Telegram bot handlers and status callbacks
│   ├── telegram_callback.py # Non-blocking Telegram status callbacks
│   ├── cola_descargas.py   # Per-process download queue and worker
│   ├── cola_logs.py        # Queue logging
│   ├── logging_config.py   # Shared logger setup
│   ├── gestion_download.py # yt-dlp download logic
│   ├── archivos.py         # Download cleanup and file rename
│   ├── acceso.py           # Access control, authorized users, auth decorator
│   ├── admin.py            # /admin commands for user management
│   ├── rutas.py            # Base paths shared by all modules
│   ├── urls.py             # Shared YouTube URL validation and video_id extraction
│   ├── templates/
│   │   └── index.html      # Web interface template
│   └── config/
│       └── usuarios_autorizados.txt.example
├── Dockerfile              # Docker image definition
├── docker-compose.yml      # Docker Compose configuration
├── requirements.txt        # Python dependencies
├── .env.example            # Single environment template (copy to .env)
├── .dockerignore
├── VERSION                 # Single source of the release version (X.Y.Z)
├── CHANGELOG.md            # Release history (Keep a Changelog format)
├── pyproject.toml          # pytest/ruff tooling config
├── tests/                  # unittest suite (runs with or without optional stubs)
├── doc/                    # Technical documentation
├── varios/                 # Documentation images
├── LICENSE
├── README.md
└── AGENTS.md               # Agent coding guidelines
```

## Build, Run, and Development Commands

### Docker Commands

Run from the repository root:

```bash
# Build the Docker image with the version from VERSION
APP_VERSION="$(cat VERSION)" docker compose build

# Run the container
docker compose up

# Run in detached mode
docker compose up -d

# View logs
docker compose logs -f

# Stop the container
docker compose down
```

### Local Development (without Docker)

```bash
# System dependency: FFmpeg (used by yt-dlp via PATH)
sudo apt update && sudo apt install ffmpeg

# Python dependencies
pip install -r requirements.txt

# Run all services configured by MODO (web, telegram or ambos)
cd app
python start.py

# Or run only the web server
cd app
python -c "from app import app; app.run(host='0.0.0.0', port=5000)"

# The app runs on http://127.0.0.1:5000
```

### Testing

Tests use the standard library `unittest` and run from the repository root:

```bash
# Run all tests
python -m unittest discover -s tests -v

# Run a single test file
python -m unittest tests.test_gestion_download -v

# Run a single test case
python -m unittest tests.test_gestion_download.TestDescargaReintento.test_reintenta_403_con_cliente_visionos -v
```

If Flask/yt-dlp/dotenv/Telegram are not installed, some tests register minimal
stubs; `tests/test_app.py` requires Flask (or run the suite in the Docker image).

### Linting

**Note:** Ruff is configured in `pyproject.toml` (line length 100, rules `E`, `F`, `I`). Use:

```bash
# Install ruff (recommended for Python)
pip install ruff

# Run ruff linter
ruff check .

# Auto-fix issues
ruff check --fix .

# Format code
ruff format .
```

## Code Style Guidelines

### General Principles

- Keep functions small and focused (under 50 lines when possible)
- Write clear, descriptive variable and function names
- Add docstrings to all public functions and classes
- Handle errors explicitly and provide meaningful error messages

### Python Version

- Target Python 3.12 (as specified in Dockerfile; 3.9+ should work)
- Use f-strings for string formatting (Python 3.6+)

### Imports

- Standard library imports first
- Third-party imports second
- Local/application imports last
- Use explicit imports (avoid `from x import *`)
- Sort imports alphabetically within each group

```python
# Correct
import os
import re
import threading
from functools import partial

import flask
import yt_dlp

from gestion_download import download_mp3, borrar_archivos
```

### Formatting

- Maximum line length: 100 characters
- Use 4 spaces for indentation (no tabs)
- Add blank lines between top-level definitions (2 lines) and method definitions (1 line)
- Use spaces around operators: `a = b + c`
- No spaces inside parentheses: `function(arg1, arg2)`

### Type Hints

- Add type hints for function parameters and return values
- Use `typing` module for complex types

```python
# Good
def download_mp3(url: str, formato: str = 'mp3') -> str | None:
    ...

# Good for complex types
from typing import Optional
def process_file(path: str) -> Optional[dict[str, Any]]:
    ...
```

### Naming Conventions

- **Variables/functions**: snake_case (`download_mp3`, `file_path`)
- **Classes**: PascalCase (`DownloadManager`, `FileHandler`)
- **Constants**: UPPER_SNAKE_CASE (`MAX_FILE_SIZE`, `DEFAULT_FORMAT`)
- **Private methods/variables**: prefix with underscore (`_internal_method`)

### Error Handling

- Use specific exception types rather than catching generic `Exception`
- Provide meaningful error messages
- Log errors appropriately (use `print` for simple cases, logging module for complex apps)
- Never expose sensitive information in error messages

```python
# Good
try:
    result = ydl.extract_info(url, download=True)
except yt_dlp.utils.DownloadError as e:
    logger.error(f"Download failed for {url}: {e}")
    return None
except yt_dlp.utils.ExtractorError as e:
    logger.error(f"Extraction failed: {e}")
    return None

# Avoid
try:
    result = ydl.extract_info(url, download=True)
except Exception as e:
    print(e)
    return None
```

### Documentation

- Use Google-style or NumPy-style docstrings
- Document all public functions with:
  - Brief description
  - Args (if applicable)
  - Returns (if applicable)
  - Raises (if applicable)

```python
def download_mp3(url: str, formato: str = 'mp3') -> str:
    """Download video/audio from URL.

    Args:
        url: The URL of the video to download.
        formato: Output format ('mp3' or 'mp4'). Defaults to 'mp3'.

    Returns:
        Path to the downloaded file.

    Raises:
        ValueError: If URL is invalid or format is not supported.
    """
```

### Flask-Specific Guidelines

- Use `request.form.get()` for form data (safer than `request.form[]`)
- Return appropriate HTTP status codes (200, 404, 500)
- Use `url_for` for generating URLs in templates
- Keep business logic out of route handlers (use separate modules)

### Docker Best Practices

- Use specific base image tags (e.g., `python:3.12-slim`, not `python:latest`)
- Use `--no-cache-dir` with pip to reduce image size
- Order Dockerfile instructions from least to most frequently changed
- Use multi-stage builds for production images

### Security Considerations

- Never commit secrets or API keys to version control
- Use environment variables for configuration
- Validate all user inputs (URLs, file paths, etc.)
- Sanitize file names before saving to prevent path traversal attacks
- Keep dependencies updated

## Common Tasks

### Adding a New Route

1. Add the route in `app.py` using the `@app.route()` decorator
2. Extract parameters using `request.args.get()` or `request.form.get()`
3. Validate inputs
4. Call business logic functions
5. Return appropriate response with status code

### Adding a New Download Format

1. Modify `gestion_download.py`
2. Add format handling in the `download_mp3` function
3. Update the HTML template if needed
4. Test the new format works

### Modifying the UI

1. Edit `app/templates/index.html`
2. Use Bootstrap or similar for quick styling
3. Test responsive behavior

## Versioning and Releases

- `master` is the stable branch and the only one that receives release tags.
  Develop in `feature/<name>` branches and merge into `master` after validation.
- `VERSION` (root, `X.Y.Z`) is the single source of the application version.
  Do not duplicate it in code, templates or `docker-compose.yml`.
- The version is exposed only in the Git tag (`vX.Y.Z`, annotated) and in the
  Docker image (`org.opencontainers.image.version` label and image tag).
- `CHANGELOG.md` records every release in Keep a Changelog format. Update the
  `[No publicado]` section with every user-visible change, and move it to the
  new version section when releasing.
- Follow SemVer: bump PATCH for fixes, MINOR for backward-compatible features
  and MAJOR for breaking changes.
- Never rebuild or move a published version tag. To roll back, check out the
  old tag and rebuild the image.

### Release checklist

1. Run the full test suite (`python -m unittest discover -s tests -v`).
2. Update `VERSION` and move the `[No publicado]` entries in `CHANGELOG.md`
   under the new version with today's date.
3. Commit the release changes on `master` (explicit paths, never `git add .`).
4. Create an annotated tag: `git tag -a vX.Y.Z -m "vX.Y.Z: <resumen>"`.
5. Push branch and tag: `git push origin master --follow-tags`.
6. Build the versioned image:
   `APP_VERSION="$(cat VERSION)" docker compose up -d --build`.
7. Verify the image:
   `docker image inspect descargador_mp3:X.Y.Z --format '{{index .Config.Labels "org.opencontainers.image.version"}}'`.

## Dependencies

- **flask**: Web framework
- **yt-dlp**: Video downloading
- **python-telegram-bot**: Telegram bot
- **python-dotenv**: `.env` loading
- **nest-asyncio**: Async loop compatibility for the Telegram process
- **ffmpeg** (system package via `apt`): media processing; no Python wrapper needed

## Contact

For questions or issues, refer to the README.md or open an issue on GitHub.
