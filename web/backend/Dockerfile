# Build depuis la RACINE du depot afin d'inclure les modules partages, benchmark/results/ et reports/ :
#   docker build -f web/backend/Dockerfile -t sql-nosql-api .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    REPO_ROOT=/app

WORKDIR /app

# Certificats CA systeme pour connexions TLS (ex. TiDB Cloud Starter)
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/*

COPY web/backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

# Code backend + modules partages importes par les services live (aucun .env copie)
COPY web/backend/app /app/web/backend/app
COPY common /app/common
COPY mongodb /app/mongodb
COPY migration /app/migration
COPY benchmark/benchmark_mysql.py /app/benchmark/benchmark_mysql.py
COPY benchmark/benchmark_explain.py /app/benchmark/benchmark_explain.py
COPY benchmark/protocol.py /app/benchmark/protocol.py
COPY benchmark/PROTOCOL.md /app/benchmark/PROTOCOL.md
COPY benchmark/results /app/benchmark/results
COPY reports /app/reports

WORKDIR /app/web/backend
EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
