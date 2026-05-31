FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app
COPY pyproject.toml README.md ./
COPY agent_orchestrator ./agent_orchestrator
COPY configs ./configs
COPY data ./data
COPY scripts ./scripts

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -e ".[dev]"

EXPOSE 8000
CMD ["uvicorn", "agent_orchestrator.api:app", "--host", "0.0.0.0", "--port", "8000"]
