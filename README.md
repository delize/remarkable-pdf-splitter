# reMarkable PDF Splitter

[![CI](https://github.com/delize/remarkable-pdf-splitter/actions/workflows/ci.yml/badge.svg)](https://github.com/delize/remarkable-pdf-splitter/actions/workflows/ci.yml)

Automatically splits tall reMarkable PDF exports into readable pages by detecting whitespace boundaries.

## The Problem

When you export handwritten notes from reMarkable (via Scrybble or other tools), they often come as single very tall pages—sometimes 60+ inches long. This makes them awkward to read, print, or navigate in PDF viewers.

## The Solution

This service watches a folder for new PDFs, detects tall "reMarkable-style" exports, and splits them into readable pages by finding natural whitespace breaks between your handwritten content.

## Features

- **Intelligent splitting** - Detects horizontal whitespace bands to split at natural breaks
- **PDF compression** - Optional Ghostscript compression with OCR-friendly presets
- **Skip detection** - Adds metadata marker to processed PDFs to avoid re-processing
- **Failure recovery** - Tracks failed files to prevent infinite retry loops
- **Same-folder support** - Can replace files in-place (input = output directory)
- **Watch mode** - Continuously monitors for new files or runs one-shot

## How It Works

1. **Watches** your Scrybble export folder for new PDFs
2. **Detects** tall PDFs (aspect ratio > 2:1 by default)
3. **Checks** if already processed (via PDF metadata marker)
4. **Renders** each page to an image
5. **Analyzes** row-by-row brightness to find horizontal whitespace bands
6. **Splits** at whitespace gaps, targeting ~700px per output page
7. **Compresses** (optional) using Ghostscript with configurable quality
8. **Outputs** properly-sized PDFs to your destination folder

## Quick Start

```bash
# Clone the repository
git clone https://github.com/delize/remarkable-pdf-splitter.git
cd remarkable-pdf-splitter

# Configure paths in .env file
cat > .env << EOF
INPUT_DIR=/path/to/scrybble/exports
OUTPUT_DIR=/path/to/obsidian/vault/reMarkable
UID=$(id -u)
GID=$(id -g)
EOF

# Build and run
docker compose up -d

# Check logs
docker compose logs -f
```

## Configuration

### Required Settings

| Variable | Description | Example |
|----------|-------------|---------|
| `INPUT_DIR` | Where Scrybble exports PDFs | `/srv/docker/scrybble/exports` |
| `OUTPUT_DIR` | Where split PDFs go | `/path/to/obsidian/vault/reMarkable` |

### Splitting Parameters

| Variable | Default | Description |
|----------|---------|-------------|
| `MIN_ASPECT_RATIO` | `2.0` | Only split PDFs taller than this ratio |
| `TARGET_PAGE_HEIGHT` | `700` | Target height per output page (pixels @ 72dpi) |
| `MIN_GAP_HEIGHT` | `25` | Minimum whitespace gap to split at |
| `WHITESPACE_THRESHOLD` | `248` | Brightness threshold (0-255) for whitespace |

### Compression Settings

| Variable | Default | Description |
|----------|---------|-------------|
| `COMPRESSION` | `light` | Compression preset (see below) |

**Compression Presets:**

| Preset | DPI | Use Case |
|--------|-----|----------|
| `none` | Original | Maximum quality, preserves all detail |
| `light` | 200 | **Default** - Good balance, OCR/Vision compatible |
| `medium` | 150 | Smaller files, still readable |
| `aggressive` | 100 | Smallest size, may affect OCR quality |

> **Note:** If you plan to use OCR or Vision LLMs on your PDFs, use `light` or `none` to preserve handwriting detail.

### Operation Mode

| Variable | Default | Description |
|----------|---------|-------------|
| `WATCH_MODE` | `true` | Continuously watch for new files |
| `PROCESS_EXISTING` | `true` | Process existing files on startup |
| `DELETE_ORIGINAL` | `false` | Delete originals after processing |
| `PROCESSED_DIR` | `` | Optional: move originals here instead of deleting |

### Tuning Tips

- **Pages too short?** Increase `TARGET_PAGE_HEIGHT` (try 900)
- **Pages too long?** Decrease `TARGET_PAGE_HEIGHT` (try 500)
- **Splitting in wrong places?** Increase `MIN_GAP_HEIGHT` (try 40-50)
- **Not splitting enough?** Decrease `MIN_GAP_HEIGHT` (try 15-20)
- **Missing split points?** Lower `WHITESPACE_THRESHOLD` (try 240)
- **Files too large?** Change `COMPRESSION` to `medium` or `aggressive`

## Docker Compose Example

```yaml
services:
  pdf-splitter:
    image: ghcr.io/delize/remarkable-pdf-splitter:latest
    container_name: remarkable-pdf-splitter
    restart: unless-stopped

    # Run as host user for volume permissions
    user: "${UID:-1000}:${GID:-1000}"

    volumes:
      - ${INPUT_DIR:-./input}:/input:ro
      - ${OUTPUT_DIR:-./output}:/output

    environment:
      - MIN_ASPECT_RATIO=2.0
      - TARGET_PAGE_HEIGHT=700
      - COMPRESSION=light
      - WATCH_MODE=true
      - PROCESS_EXISTING=true
```

## Integration with Scrybble

If you're running Scrybble, point `INPUT_DIR` to wherever Scrybble saves exported PDFs:

```yaml
services:
  pdf-splitter:
    image: ghcr.io/delize/remarkable-pdf-splitter:latest
    container_name: remarkable-pdf-splitter
    restart: unless-stopped
    user: "${UID:-1000}:${GID:-1000}"
    volumes:
      # Mount Scrybble's export directory (read-only)
      - /srv/docker/scrybble/efs/exports:/input:ro
      # Mount your Obsidian vault
      - /path/to/obsidian/vault/reMarkable:/output
    environment:
      - MIN_ASPECT_RATIO=2.0
      - TARGET_PAGE_HEIGHT=700
      - COMPRESSION=light
```

## Same-Folder Mode

To replace files in-place (input and output are the same directory):

```yaml
volumes:
  - /path/to/pdfs:/input
  - /path/to/pdfs:/output  # Same path, no :ro flag
```

The splitter will:
1. Detect the file is being replaced
2. Write to a temp file first
3. Delete the original and move the temp file
4. Add a metadata marker so it won't be re-processed

## Standalone Usage (No Docker)

```bash
# Install system dependencies
apt install poppler-utils ghostscript

# Install Python dependencies
pip install pypdf pillow numpy watchdog

# Set environment variables
export INPUT_DIR=/path/to/input
export OUTPUT_DIR=/path/to/output
export COMPRESSION=light

# Run
python pdf_splitter.py
```

## One-Shot Processing

To process files once without watching:

```bash
docker compose run --rm -e WATCH_MODE=false pdf-splitter
```

Or add to cron:

```bash
# Process every hour
0 * * * * cd /path/to/remarkable-pdf-splitter && docker compose run --rm -e WATCH_MODE=false pdf-splitter
```

## Troubleshooting

### Permission denied errors

The container runs as a non-root user. Set your UID/GID in `.env`:

```bash
echo "UID=$(id -u)" >> .env
echo "GID=$(id -g)" >> .env
docker compose up -d
```

### PDFs not being processed

1. Check the logs: `docker compose logs -f`
2. Verify the PDF's aspect ratio—might be below `MIN_ASPECT_RATIO`
3. Check if already processed: "Skipping - already split (has metadata marker)"
4. Ensure the input directory is mounted correctly

### File keeps getting reprocessed

The splitter adds a `/RemarkableSplitter` metadata field to processed PDFs. If you're seeing repeated processing:
1. The file might be failing (check logs for errors)
2. After 3 failures, the file is skipped until container restart

### Splits in wrong places

1. View your PDF at actual size to see the whitespace gaps
2. Adjust `MIN_GAP_HEIGHT` (higher = more conservative splitting)
3. Adjust `WHITESPACE_THRESHOLD` if your paper has a gray background

### Output files too large

1. Enable compression: `COMPRESSION=light` (default)
2. For smaller files: `COMPRESSION=medium` or `COMPRESSION=aggressive`
3. Note: Aggressive compression may affect OCR/Vision quality

### Container keeps restarting

Large PDFs may exceed memory limits. Check docker-compose.yml:

```yaml
deploy:
  resources:
    limits:
      memory: 2G  # Increase if needed
```

## License

MIT - do whatever you want with it.
