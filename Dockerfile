FROM python:3.12-slim
LABEL org.opencontainers.image.authors="IgnacioGovantes <ignaciogovo@gmail.com>"

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt

RUN pip install --no-cache-dir -r requirements.txt

COPY VERSION /VERSION
COPY app/ /app

EXPOSE 5000

CMD ["python", "start.py"]
