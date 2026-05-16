FROM python:3.11-slim AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- Final stage ---
FROM python:3.11-slim

# Labels for container metadata (overridden by CI/CD)
LABEL org.opencontainers.image.title="reMarkable PDF Splitter" \
      org.opencontainers.image.description="Automatically splits tall reMarkable PDF exports into readable pages" \
      org.opencontainers.image.licenses="MIT"

# Install runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    poppler-utils \
    ghostscript \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create non-root user for security
RUN useradd --create-home --shell /bin/bash appuser

# Create app directory
WORKDIR /app

# Copy application
COPY pdf_splitter.py .

# Create default directories with proper permissions
RUN mkdir -p /input /output /processed \
    && chown -R appuser:appuser /app /input /output /processed

# Environment variables with defaults
ENV INPUT_DIR=/input \
    OUTPUT_DIR=/output \
    PROCESSED_DIR="" \
    MIN_ASPECT_RATIO=2.0 \
    TARGET_PAGE_HEIGHT=700 \
    MIN_GAP_HEIGHT=25 \
    WHITESPACE_THRESHOLD=248 \
    WATCH_MODE=true \
    PROCESS_EXISTING=true \
    DELETE_ORIGINAL=false \
    COMPRESSION=light \
    PYTHONUNBUFFERED=1

# Health check - verify the splitter is PID 1 (no procps dependency)
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD grep -q pdf_splitter /proc/1/cmdline || exit 1

# Run as non-root user
USER appuser

# Use exec form for proper signal handling
CMD ["python", "pdf_splitter.py"]
