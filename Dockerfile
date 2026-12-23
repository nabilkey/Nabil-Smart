FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" websockets

COPY server.py .
COPY templates ./templates
COPY assets ./assets

RUN mkdir -p /app/data

ENV PORT=8000
ENV NEBA_DB_PATH=/app/data/neba_users.db
EXPOSE 8000

CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT}"]
