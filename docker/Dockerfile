FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Create non-root user for container security
RUN groupadd --system jobmaster && useradd --system --gid jobmaster --create-home jobmaster

COPY requirements.txt pyproject.toml ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY data_engineering ./data_engineering

RUN mkdir -p /app/data_lake && chown -R jobmaster:jobmaster /app
USER jobmaster

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

CMD ["uvicorn", "data_engineering.api_bridge.app:create_api_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
