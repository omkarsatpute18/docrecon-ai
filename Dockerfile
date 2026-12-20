FROM python:3.13-slim-bookworm

# Configure Python and Tesseract
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TESSERACT_CMD=/usr/bin/tesseract

# Install Linux system dependencies
RUN apt-get update && apt-get install -y \
    --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-osd \
    libgomp1 \
    libglib2.0-0 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Set application directory
WORKDIR /app

# Install Python dependencies
COPY requirements.txt .

RUN python -m pip install \
    --no-cache-dir \
    -r requirements.txt

# Create non-root application user
RUN groupadd --system docrecon \
    && useradd --system \
       --gid docrecon \
       --home-dir /app \
       docrecon

# Copy application source code
COPY . .

# Create writable application directories
RUN mkdir -p /app/storage \
    /app/data \
    /app/reports \
    && chown -R docrecon:docrecon \
       /app/storage \
       /app/data \
       /app/reports

# Run without root privileges
USER docrecon

# Application port
EXPOSE 8000

# Start FastAPI
CMD ["python", "-m", "uvicorn", "app.api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]