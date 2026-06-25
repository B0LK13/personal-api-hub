FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY personal_api_hub ./personal_api_hub

RUN pip install --no-cache-dir .

EXPOSE 8000

CMD ["python", "-m", "personal_api_hub", "--host", "0.0.0.0", "--port", "8000", "--db", "/app/vibe_coding.db"]
