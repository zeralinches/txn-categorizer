# Сервис категоризации транзакций. Модели (models/releases/*) входят в образ, версия выбирается MODEL_VERSION.
ARG BASE_IMAGE=python:3.13-slim
FROM ${BASE_IMAGE}

ARG GIT_COMMIT=unknown
LABEL org.opencontainers.image.title="txn-categorizer" \
      org.opencontainers.image.revision="${GIT_COMMIT}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MODELS_DIR=/app/models/releases \
    MODEL_VERSION=current \
    MODEL_BACKEND=sklearn \
    REQUEST_LOG_PATH=/app/logs/requests.jsonl \
    GIT_COMMIT=${GIT_COMMIT}

WORKDIR /app
COPY requirements-serve.txt .
# pip_ca — необязательный секрет с CA корпоративного прокси (docker build --secret id=pip_ca,src=...)
RUN --mount=type=secret,id=pip_ca,required=false \
    if [ -f /run/secrets/pip_ca ]; then export PIP_CERT=/run/secrets/pip_ca; fi; \
    python -m pip install --no-cache-dir -r requirements-serve.txt

COPY txncat/ txncat/
COPY app/ app/
COPY models/releases/ models/releases/
RUN mkdir -p /app/logs && chown -R 10001:10001 /app/logs
USER 10001

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status==200 else 1)"
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
