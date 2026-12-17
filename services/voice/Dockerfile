# EZARIA voice (lot 06) : Whisper local via faster-whisper, CPU int8. Meme base epinglee que l'API.
FROM python:3.12-slim@sha256:2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONPATH=/app/src HF_HUB_OFFLINE=1

RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.lock.txt .
RUN pip install --require-hashes --no-deps -r requirements.lock.txt \
 && useradd --system --uid 10001 --no-create-home ezaria
COPY src ./src
USER 10001
EXPOSE 8010
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8010/health/live', timeout=3).status == 200 else 1)"
CMD ["uvicorn", "ezaria_voice.app:app", "--host", "0.0.0.0", "--port", "8010"]
