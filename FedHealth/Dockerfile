# Use a lightweight python image
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY requirements-runtime.txt requirements-runtime.txt
COPY requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy client code, shared models, utils, and config
COPY . .

# Set python path
ENV PYTHONPATH=/app
ENV CLIENT_ID=1
ENV SERVER_ADDRESS=127.0.0.1:8080

# Default command (overridden per client service in docker-compose.yml)
CMD ["python", "hospital_node.py"]
