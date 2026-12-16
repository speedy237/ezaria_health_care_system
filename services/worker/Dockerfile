# EZARIA worker (lot 02). Image de base epinglee par digest (python 3.12.14-slim, deja presente).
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
COPY src ./src
USER 10001
ENTRYPOINT ["python", "-m", "ezaria_worker.cli"]
CMD ["inventory"]
