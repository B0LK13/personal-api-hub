FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV VIBE_DB_PATH=/data/vibe_coding.db

WORKDIR /app

COPY pyproject.toml README.md ./
COPY personal_api_hub ./personal_api_hub

RUN pip install --no-cache-dir . \
    && mkdir -p /data \
    && useradd -m appuser \
    && chown appuser:appuser /data

USER appuser

EXPOSE 8000

CMD ["python", "-m", "personal_api_hub", "--host", "0.0.0.0"]
