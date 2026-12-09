FROM python:3.11-slim

WORKDIR /app

# Install Poetry
RUN pip install poetry

# Configure Poetry (no venv in container)
RUN poetry config virtualenvs.create false

# Install dependencies (without project)
COPY pyproject.toml poetry.lock* ./
RUN poetry install --only main --no-interaction --no-ansi --no-root

# Copy code and README
COPY src/ ./src/
COPY README.md ./

# Install project
RUN poetry install --only main --no-interaction --no-ansi

# Expose port
EXPOSE 8000

# Start service with live reload
CMD ["uvicorn", "semantic_model_provider.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
