FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml alembic.ini ./
COPY alembic ./alembic
COPY src ./src

RUN uv pip install --system --no-cache .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn verigate_api.main:app --host 0.0.0.0 --port 8000"]
