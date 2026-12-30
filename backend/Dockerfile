# Build from the backend folder:  docker build -t smart-dukandar-api .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DUKANDAR_DB=/data/dukandar.db \
    PORT=8000

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY ml ./ml
COPY scripts ./scripts

# Non-root user; /data holds the SQLite file (mount a volume there).
RUN useradd --system --uid 10001 --home-dir /app dukandar \
    && mkdir -p /data \
    && chown -R dukandar:dukandar /data /app
USER dukandar
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','8000'), timeout=4)" || exit 1

# Shell form so $PORT (set by Render, Railway, Fly) is honoured.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
