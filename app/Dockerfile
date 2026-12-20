FROM python:3.12-slim
LABEL org.opencontainers.image.authors="IgnacioGovantes <ignaciogovo@gmail.com>"

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY . /app

RUN pip install --no-cache-dir flask 'yt-dlp[default,deno]' python-telegram-bot==20.8 python-dotenv nest-asyncio

EXPOSE 5000

CMD ["python", "start.py"]
