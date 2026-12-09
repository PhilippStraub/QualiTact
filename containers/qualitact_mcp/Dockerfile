FROM python:3.11-slim

WORKDIR /app

RUN pip install poetry

RUN poetry config virtualenvs.create false

COPY pyproject.toml poetry.lock* ./
RUN poetry install --only main --no-interaction --no-ansi --no-root

COPY src/ ./src/
COPY README.md ./

RUN poetry install --only main --no-interaction --no-ansi

EXPOSE 8000

CMD ["uvicorn", "qualitact_mcp.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
