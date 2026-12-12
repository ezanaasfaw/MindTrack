# Works on Fly.io, Railway, Google Cloud Run, Koyeb, etc. Mount a volume at /data to keep the database.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8080 DATABASE_PATH=/data/mindtrack.db HTTPS_ONLY=1 PYTHONUNBUFFERED=1
RUN mkdir -p /data
EXPOSE 8080
# One worker: SQLite has a single writer and the login throttle lives in memory. Threads handle concurrency.
CMD gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT app:application
