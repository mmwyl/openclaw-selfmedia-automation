FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY tasks/ ./tasks/
CMD ["celery", "-A", "tasks.scheduler", "worker", "--beat", "--loglevel=info"]
