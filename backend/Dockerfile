FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Create non-root runtime user
RUN groupadd --gid 1000 appgroup && \
    useradd --uid 1000 --gid appgroup --shell /bin/bash --create-home appuser

# Install dependencies first for layer caching
COPY pyproject.toml ./
RUN pip install --upgrade pip && \
    pip install ".[dev]"

# Copy application source
COPY . .

# Prepare persistent mount points with least-privilege ownership and permissions
RUN mkdir -p /data/staging /data/sessions /data/secrets && \
    chmod 750 /data/staging && \
    chmod 700 /data/sessions /data/secrets && \
    chown -R appuser:appgroup /app /data/staging /data/sessions /data/secrets

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
