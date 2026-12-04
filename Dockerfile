FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CAMPUSPILOT_VECTOR_DB_DIR=/data/vector_db

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend
COPY decision_engine ./decision_engine
COPY alembic ./alembic
COPY alembic.ini .

RUN mkdir -p /data/vector_db

EXPOSE 8000

# Single worker required while using in-process FAISS threading.Lock
CMD ["sh", "-c", "alembic upgrade head && uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
