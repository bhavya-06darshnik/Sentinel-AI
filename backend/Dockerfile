FROM python:3.11-slim

WORKDIR /app

# Install uv for fast dependency resolution
RUN pip install --no-cache-dir uv

COPY pyproject.toml ./
COPY app ./app

RUN uv pip install --system --no-cache .

ENV DATA_DIR=/app/data \
    BACKEND_HOST=0.0.0.0 \
    PORT=7860

RUN mkdir -p /app/data && chmod -R 777 /app/data

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
