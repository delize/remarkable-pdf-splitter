# reMarkable PDF Splitter

Automatically splits tall reMarkable PDF exports into readable pages by detecting whitespace boundaries.

## The Problem

When you export handwritten notes from reMarkable (via Scrybble or other tools), they often come as single very tall pages—sometimes 60+ inches long. This makes them awkward to read, print, or navigate in PDF viewers.

## The Solution

This service watches a folder for new PDFs, detects tall "reMarkable-style" exports, and splits them into readable pages by finding natural whitespace breaks between your handwritten content.

## How It Works

1. **Watches** your Scrybble export folder for new PDFs
2. **Detects** tall PDFs (aspect ratio > 2:1 by default)
3. **Renders** each page to an image
4. **Analyzes** row-by-row brightness to find horizontal whitespace bands
5. **Splits** at whitespace gaps, targeting ~700px per output page
6. **Outputs** properly-sized PDFs to your Obsidian vault (or wherever you want)

## Quick Start

```bash
# Clone/copy this folder to your server
cd remarkable-pdf-splitter

# Configure paths
cp .env.example .env
nano .env  # Set INPUT_DIR and OUTPUT_DIR

# Build and run
docker-compose up -d

# Check logs
docker-compose logs -f
```

## Configuration

### Required Settings

| Variable | Description | Example |
|----------|-------------|---------|
| `INPUT_DIR` | Where Scrybble exports PDFs | `/srv/docker/scrybble/exports` |
| `OUTPUT_DIR` | Where split PDFs go | `/path/to/obsidian/vault/reMarkable` |

### Tuning Parameters

| Variable | Default | Description |
|----------|---------|-------------|
| `MIN_ASPECT_RATIO` | `2.0` | Only split PDFs taller than this ratio |
| `TARGET_PAGE_HEIGHT` | `700` | Target height per output page (pixels @ 72dpi) |
| `MIN_GAP_HEIGHT` | `25` | Minimum whitespace gap to split at |
| `WHITESPACE_THRESHOLD` | `248` | Brightness threshold (0-255) for whitespace |
| `WATCH_MODE` | `true` | Continuously watch for new files |
| `PROCESS_EXISTING` | `true` | Process existing files on startup |
| `DELETE_ORIGINAL` | `false` | Delete originals after processing |

### Tuning Tips

- **Pages too short?** Increase `TARGET_PAGE_HEIGHT` (try 900)
- **Pages too long?** Decrease `TARGET_PAGE_HEIGHT` (try 500)
- **Splitting in wrong places?** Increase `MIN_GAP_HEIGHT` (try 40-50)
- **Not splitting enough?** Decrease `MIN_GAP_HEIGHT` (try 15-20)
- **Missing split points?** Lower `WHITESPACE_THRESHOLD` (try 240)

## Integration with Scrybble

If you're running Scrybble, point `INPUT_DIR` to wherever Scrybble saves exported PDFs. The exact path depends on your Scrybble configuration—check your Scrybble docker-compose for the `efs` or storage volume mount.

Example integration:

```yaml
# In your main docker-compose or a separate one
services:
  pdf-splitter:
    build: ./remarkable-pdf-splitter
    container_name: remarkable-pdf-splitter
    restart: unless-stopped
    volumes:
      # Mount Scrybble's export directory (read-only)
      - /srv/docker/scrybble/efs/exports:/input:ro
      # Mount your Obsidian vault
      - /path/to/obsidian/vault/reMarkable:/output
    environment:
      - MIN_ASPECT_RATIO=2.0
      - TARGET_PAGE_HEIGHT=700
```

## Standalone Usage (No Docker)

```bash
# Install dependencies
pip install pypdf pillow numpy watchdog
apt install poppler-utils  # for pdftoppm

# Set environment variables
export INPUT_DIR=/path/to/input
export OUTPUT_DIR=/path/to/output

# Run
python pdf_splitter.py
```

## One-Shot Processing

To process files once without watching:

```bash
docker-compose run --rm -e WATCH_MODE=false pdf-splitter
```

Or add to cron:

```bash
# Process every hour
0 * * * * cd /path/to/remarkable-pdf-splitter && docker-compose run --rm -e WATCH_MODE=false pdf-splitter
```

## Troubleshooting

### PDFs not being processed

1. Check the logs: `docker-compose logs -f`
2. Verify the PDF's aspect ratio—might be below `MIN_ASPECT_RATIO`
3. Ensure the input directory is mounted correctly

### Splits in wrong places

1. View your PDF at actual size to see the whitespace gaps
2. Adjust `MIN_GAP_HEIGHT` (higher = more conservative splitting)
3. Adjust `WHITESPACE_THRESHOLD` if your paper has a gray background

### Output looks wrong

1. Check if the PDF has unusual dimensions or embedded fonts
2. Try processing a simple handwritten note first
3. Check available disk space in the output directory

## License

MIT - do whatever you want with it.
