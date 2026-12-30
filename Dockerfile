# Hugging Face Spaces (Docker SDK). One container: API under /api + built frontend at /.
# HF looks for a file named "Dockerfile" in the Space repo root, so this file is also saved as ./Dockerfile.

# ---- stage 1: build the frontend
FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- stage 2: runtime
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    HOME=/home/user PATH=/home/user/.local/bin:$PATH \
    DUKANDAR_DB=/tmp/dukandar.db DUKANDAR_STATIC=/home/user/app/static \
    PORT=7860

# Hugging Face runs containers as uid 1000
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app

COPY --chown=user backend/requirements.txt ./requirements.txt
RUN pip install --user -r requirements.txt

COPY --chown=user backend/app ./app
COPY --chown=user backend/ml ./ml
COPY --chown=user backend/scripts ./scripts
COPY --chown=user --from=web /web/dist ./static

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:7860/healthz', timeout=4)" || exit 1

CMD ["python", "-m", "uvicorn", "app.serve:app", "--host", "0.0.0.0", "--port", "7860", "--proxy-headers", "--forwarded-allow-ips", "*"]
