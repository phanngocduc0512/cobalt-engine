FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source and required data
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY data/markdown/ ./data/markdown/
COPY data/state/ ./data/state/
COPY main.py .

# Create log directory
RUN mkdir -p logs

ENV TZ=Asia/Ho_Chi_Minh
EXPOSE 8000

# Web UI + in-process daily sync scheduler (09:00).
# One-off sync: docker run ... python main.py
CMD ["uvicorn", "src.web.app:app", "--host", "0.0.0.0", "--port", "8000"]
