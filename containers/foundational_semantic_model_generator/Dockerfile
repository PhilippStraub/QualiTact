FROM python:3.11-slim

WORKDIR /app

# Poetry installieren
RUN pip install poetry

# Poetry-Konfiguration (keine venv im Container)
RUN poetry config virtualenvs.create false

# Dependencies installieren (ohne Projekt)
COPY pyproject.toml poetry.lock* ./
RUN poetry install --only main --no-interaction --no-ansi --no-root

# Code und README kopieren
COPY src/ ./src/
COPY README.md ./

# Projekt installieren
RUN poetry install --only main --no-interaction --no-ansi

# Port exposieren
EXPOSE 8000

# Service starten
CMD ["python", "-m", "foundational_semantic_model_generator.main"]
