.PHONY: build run stop logs clean rebuild shell test-run help pull run-ghcr stop-ghcr restart status test test-cov lint lint-fix validate install-dev check

# Default target
help:
	@echo "reMarkable PDF Splitter - Docker Commands"
	@echo ""
	@echo "Usage: make <target>"
	@echo ""
	@echo "Local Build:"
	@echo "  build      Build the Docker image locally"
	@echo "  run        Start the container in detached mode"
	@echo "  stop       Stop the running container"
	@echo "  restart    Restart the container"
	@echo "  logs       Follow container logs"
	@echo "  status     Show container status and health"
	@echo "  shell      Open a shell in the running container"
	@echo "  test-run   Run once (process existing files, then exit)"
	@echo "  clean      Remove container and image"
	@echo "  rebuild    Clean and rebuild from scratch"
	@echo ""
	@echo "GitHub Container Registry:"
	@echo "  pull       Pull latest image from ghcr.io"
	@echo "  run-ghcr   Run using pre-built image from ghcr.io"
	@echo "  stop-ghcr  Stop ghcr container"
	@echo ""
	@echo "Setup (local build):"
	@echo "  1. Copy .env.example to .env"
	@echo "  2. Edit .env with your INPUT_DIR and OUTPUT_DIR paths"
	@echo "  3. Run: make build && make run"
	@echo ""
	@echo "Setup (from registry):"
	@echo "  1. Copy .env.example to .env"
	@echo "  2. Edit .env with your paths"
	@echo "  3. Run: make pull && make run-ghcr"
	@echo ""
	@echo "Development & Testing:"
	@echo "  install-dev  Install development dependencies"
	@echo "  test         Run unit tests"
	@echo "  test-cov     Run tests with coverage report"
	@echo "  lint         Run linter (ruff)"
	@echo "  lint-fix     Auto-fix linting issues"
	@echo "  validate     Run validation script"
	@echo "  check        Run all checks (lint + test + validate)"

# Build the Docker image
build:
	docker compose build

# Start the container
run:
	docker compose up -d
	@echo "Container started. Use 'make logs' to view output."

# Stop the container
stop:
	docker compose down

# Restart the container
restart:
	docker compose restart

# Follow logs
logs:
	docker compose logs -f

# Show status
status:
	@echo "=== Container Status ==="
	@docker compose ps
	@echo ""
	@echo "=== Health Check ==="
	@docker inspect --format='{{.State.Health.Status}}' remarkable-pdf-splitter 2>/dev/null || echo "Container not running"

# Open shell in container
shell:
	docker compose exec pdf-splitter /bin/bash

# Run once (one-shot mode)
test-run:
	docker compose run --rm -e WATCH_MODE=false pdf-splitter

# Clean up
clean:
	docker compose down --rmi local -v

# Full rebuild
rebuild: clean build
	@echo "Rebuild complete. Run 'make run' to start."

# --- GitHub Container Registry ---

# Pull latest image from ghcr.io
pull:
	docker compose -f docker-compose.ghcr.yml pull

# Run using pre-built image from ghcr.io
run-ghcr:
	docker compose -f docker-compose.ghcr.yml up -d
	@echo "Container started from ghcr.io. Use 'make logs' to view output."

# Stop ghcr container
stop-ghcr:
	docker compose -f docker-compose.ghcr.yml down

# --- Development & Testing ---

# Install development dependencies
install-dev:
	pip install -e ".[dev]"

# Run tests
test:
	pytest

# Run tests with coverage
test-cov:
	pytest --cov=. --cov-report=html --cov-report=term-missing
	@echo "Coverage report: htmlcov/index.html"

# Run linter
lint:
	ruff check .
	ruff format --check .

# Fix linting issues
lint-fix:
	ruff check --fix .
	ruff format .

# Run validation script
validate:
	python scripts/validate.py --verbose

# Run all checks (lint + test + validate)
check: lint test validate
	@echo "All checks passed!"
