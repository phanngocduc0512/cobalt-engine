FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source.
# Markdown is regenerated on every run. The committed manifest only seeds
# state for documents uploaded before hashes were stored in Gemini metadata.
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY data/state/sync_manifest.json ./data/state/sync_manifest.json
COPY main.py .

RUN mkdir -p data/markdown data/state logs

ENV TZ=Asia/Ho_Chi_Minh
ENV PYTHONUNBUFFERED=1

# Default: run ONE sync cycle and exit (exit code 0 = success).
# Cloud schedulers (Railway, DigitalOcean, ...) start this on a cron.
CMD ["python", "main.py"]

# Chat UI + in-process 09:00 scheduler (single instance only):
#   docker run -p 8000:8000 --env-file .env <image> \
#     uvicorn src.web.app:app --host 0.0.0.0 --port 8000
