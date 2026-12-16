# EZARIA API (lot 03). Image de base epinglee par digest (python 3.12.14-slim, deja presente).
FROM python:3.12-slim@sha256:2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONPATH=/app/src

# Correctifs de securite Debian appliques a la construction (lot 08 : Trivy signalait
# openssl, glibc, zlib, zstd... corrigeables dans l'image de base epinglee).
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.lock.txt .
RUN pip install --require-hashes --no-deps -r requirements.lock.txt \
 && useradd --system --uid 10001 --no-create-home ezaria
COPY models ./models
COPY eval ./eval
COPY src ./src
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3).status == 200 else 1)"
CMD ["uvicorn", "ezaria_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
