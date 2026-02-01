#!/usr/bin/env python3
"""
reMarkable PDF Splitter
Watches for tall PDFs (typical reMarkable exports) and splits them at whitespace boundaries.
"""

import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image
from pypdf import PdfReader, PdfWriter
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

# Global flag for graceful shutdown
shutdown_requested = False

# Track files we've recently written to avoid re-processing
# Maps absolute path -> timestamp when written
recently_written: dict[str, float] = {}
RECENTLY_WRITTEN_TTL = 10  # Seconds to ignore a file after we write it

# Track files that failed processing to avoid infinite retry loops
# Maps absolute path -> (timestamp, failure count)
failed_files: dict[str, tuple[float, int]] = {}
FAILED_FILE_RETRY_DELAY = 300  # Wait 5 minutes before retrying a failed file
MAX_FAILURES = 3  # After this many failures, skip until container restart

# PDF metadata marker to identify already-split files
SPLIT_MARKER_KEY = "/RemarkableSplitter"
SPLIT_MARKER_VALUE = "processed"

# Configuration via environment variables
INPUT_DIR = os.environ.get("INPUT_DIR", "/input")
OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "/output")
PROCESSED_DIR = os.environ.get("PROCESSED_DIR", "")  # Optional: move originals here
MIN_ASPECT_RATIO = float(os.environ.get("MIN_ASPECT_RATIO", "2.0"))  # Only split if height/width > this
TARGET_PAGE_HEIGHT = int(os.environ.get("TARGET_PAGE_HEIGHT", "700"))  # Target height in pixels
MIN_GAP_HEIGHT = int(os.environ.get("MIN_GAP_HEIGHT", "25"))  # Minimum whitespace gap to consider
WHITESPACE_THRESHOLD = int(os.environ.get("WHITESPACE_THRESHOLD", "248"))  # 0-255, higher = more strict
WATCH_MODE = os.environ.get("WATCH_MODE", "true").lower() == "true"
PROCESS_EXISTING = os.environ.get("PROCESS_EXISTING", "true").lower() == "true"
DELETE_ORIGINAL = os.environ.get("DELETE_ORIGINAL", "false").lower() == "true"
COMPRESSION = os.environ.get("COMPRESSION", "light").lower()  # none, light, medium, aggressive

# Compression presets: maps preset name to target DPI
COMPRESSION_PRESETS = {
    "none": None,
    "light": 200,
    "medium": 150,
    "aggressive": 100,
}

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


def is_already_split(pdf_path: str) -> bool:
    """
    Check if a PDF has already been processed by this splitter.
    Looks for our custom metadata marker in the PDF.
    """
    try:
        reader = PdfReader(pdf_path)
        metadata = reader.metadata
        if metadata and SPLIT_MARKER_KEY in metadata:
            return metadata[SPLIT_MARKER_KEY] == SPLIT_MARKER_VALUE
        return False
    except Exception:
        return False


def compress_pdf(input_path: str, output_path: str, preset: str = "light") -> bool:
    """
    Compress a PDF using Ghostscript.

    Presets:
        - none: No compression (just copy)
        - light: 200 DPI - minimal quality loss, good for OCR/Vision
        - medium: 150 DPI - balanced size/quality
        - aggressive: 100 DPI - smallest size, may affect OCR

    Returns:
        bool: True if successful, False otherwise
    """
    target_dpi = COMPRESSION_PRESETS.get(preset)

    if target_dpi is None:
        # No compression requested, just copy
        if input_path != output_path:
            shutil.copy2(input_path, output_path)
        return True

    try:
        # Get original size for logging
        original_size = os.path.getsize(input_path)

        result = subprocess.run(
            [
                "gs",
                "-sDEVICE=pdfwrite",
                "-dCompatibilityLevel=1.4",
                "-dPDFSETTINGS=/ebook",
                "-dDownsampleColorImages=true",
                f"-dColorImageResolution={target_dpi}",
                "-dDownsampleGrayImages=true",
                f"-dGrayImageResolution={target_dpi}",
                "-dDownsampleMonoImages=true",
                f"-dMonoImageResolution={target_dpi}",
                "-dNOPAUSE",
                "-dQUIET",
                "-dBATCH",
                f"-sOutputFile={output_path}",
                input_path,
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )

        if result.returncode != 0:
            logger.error(f"Ghostscript compression failed: {result.stderr}")
            return False

        # Log compression results
        new_size = os.path.getsize(output_path)
        reduction = (1 - new_size / original_size) * 100
        logger.info(
            f"Compressed: {original_size / 1024 / 1024:.1f}MB -> "
            f"{new_size / 1024 / 1024:.1f}MB ({reduction:.0f}% reduction)"
        )
        return True

    except subprocess.TimeoutExpired:
        logger.error("Ghostscript compression timed out")
        return False
    except FileNotFoundError:
        logger.warning("Ghostscript not installed, skipping compression")
        if input_path != output_path:
            shutil.copy2(input_path, output_path)
        return True
    except Exception as e:
        logger.error(f"Compression error: {e}")
        return False


def find_best_splits(image_path: str, target_page_height: int = 700,
                     min_gap: int = 25, whitespace_threshold: int = 248) -> tuple[list[int], int]:
    """
    Find split points that create roughly equal page heights, cutting at whitespace.

    Returns:
        tuple: (list of y-coordinates to split at, total image height)
    """
    img = Image.open(image_path).convert('L')
    arr = np.array(img)
    height, width = arr.shape

    # Calculate mean brightness for each row
    row_means = np.mean(arr, axis=1)
    is_white_row = row_means > whitespace_threshold

    # Find all potential split points (centers of whitespace gaps)
    potential_splits = []
    in_gap = False
    gap_start = 0

    for y in range(height):
        if is_white_row[y] and not in_gap:
            in_gap = True
            gap_start = y
        elif not is_white_row[y] and in_gap:
            gap_height = y - gap_start
            if gap_height >= min_gap:
                potential_splits.append({
                    'y': gap_start + gap_height // 2,
                    'gap_size': gap_height
                })
            in_gap = False

    if not potential_splits:
        return [], height

    # Greedily select splits to create ~target_page_height segments
    selected_splits = []
    last_split = 0

    for split in potential_splits:
        distance_from_last = split['y'] - last_split

        # If we've accumulated enough height, consider taking this split
        if distance_from_last >= target_page_height * 0.7:
            # Look ahead to see if there's a bigger gap soon
            better_option = None
            for future in potential_splits:
                if future['y'] > split['y'] and future['y'] - last_split <= target_page_height * 1.3:
                    if future['gap_size'] > split['gap_size'] * 1.3:
                        better_option = future
                        break

            chosen = better_option if better_option else split
            selected_splits.append(chosen['y'])
            last_split = chosen['y']

    return selected_splits, height


def should_split_pdf(pdf_path: str, min_aspect_ratio: float = 2.0) -> bool:
    """
    Check if a PDF should be split based on aspect ratio.
    reMarkable exports are typically very tall (high aspect ratio).
    """
    try:
        reader = PdfReader(pdf_path)
        for page in reader.pages:
            width = float(page.mediabox.width)
            height = float(page.mediabox.height)
            if height / width > min_aspect_ratio:
                return True
        return False
    except Exception as e:
        logger.error(f"Error checking PDF {pdf_path}: {e}")
        return False


def split_pdf(input_path: str, output_path: str) -> bool:
    """
    Split a tall PDF into multiple pages based on whitespace detection.

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        reader = PdfReader(input_path)
        writer = PdfWriter()

        with tempfile.TemporaryDirectory() as tmpdir:
            # Render PDF pages to images
            logger.info(f"Rendering {len(reader.pages)} pages to images...")
            subprocess.run(
                ["pdftoppm", "-png", "-r", "72", input_path, f"{tmpdir}/page"],
                check=True,
                capture_output=True
            )

            total_output_pages = 0

            for page_num, page in enumerate(reader.pages):
                img_path = f"{tmpdir}/page-{page_num + 1}.png"

                pdf_width = float(page.mediabox.width)
                pdf_height = float(page.mediabox.height)

                if not os.path.exists(img_path):
                    logger.warning(f"Image not found for page {page_num + 1}, keeping original")
                    writer.add_page(page)
                    total_output_pages += 1
                    continue

                img = Image.open(img_path)
                img_height = img.height

                # Check if this page needs splitting
                aspect_ratio = pdf_height / pdf_width
                if aspect_ratio <= MIN_ASPECT_RATIO:
                    logger.info(f"Page {page_num + 1}: aspect ratio {aspect_ratio:.1f} <= {MIN_ASPECT_RATIO}, keeping as-is")
                    writer.add_page(page)
                    total_output_pages += 1
                    continue

                scale = pdf_height / img_height
                splits, _ = find_best_splits(
                    img_path,
                    target_page_height=TARGET_PAGE_HEIGHT,
                    min_gap=MIN_GAP_HEIGHT,
                    whitespace_threshold=WHITESPACE_THRESHOLD
                )

                logger.info(f"Page {page_num + 1}: {img_height}px tall, {len(splits)} splits found")

                if not splits:
                    writer.add_page(page)
                    total_output_pages += 1
                else:
                    # Convert to PDF coordinates and create segments
                    pdf_splits = sorted([pdf_height - (y * scale) for y in splits], reverse=True)
                    boundaries = [pdf_height] + pdf_splits + [0]

                    for i in range(len(boundaries) - 1):
                        top = boundaries[i]
                        bottom = boundaries[i + 1]
                        segment_height = top - bottom

                        if segment_height < 30:  # Skip tiny segments
                            continue

                        new_page = writer.add_blank_page(pdf_width, segment_height)
                        new_page.merge_page(page)
                        new_page.mediabox.lower_left = (0, bottom)
                        new_page.mediabox.upper_right = (pdf_width, top)
                        total_output_pages += 1

            # Add metadata marker to identify this as a processed file
            writer.add_metadata({SPLIT_MARKER_KEY: SPLIT_MARKER_VALUE})

            # Write output
            writer.write(output_path)
            logger.info(f"Created {output_path} with {total_output_pages} pages")
            return True

    except Exception as e:
        logger.error(f"Error splitting PDF {input_path}: {e}")
        return False


def process_pdf(pdf_path_str: str) -> None:
    """Process a single PDF file."""
    pdf_path = Path(pdf_path_str).resolve()

    if pdf_path.suffix.lower() != '.pdf':
        return

    # Check if this file was recently written by us (avoid re-processing)
    abs_path = str(pdf_path)
    if abs_path in recently_written:
        if time.time() - recently_written[abs_path] < RECENTLY_WRITTEN_TTL:
            logger.debug(f"Skipping {pdf_path.name} - recently written by us")
            return
        else:
            # TTL expired, remove from tracking
            del recently_written[abs_path]

    # Check if this file has failed too many times
    if abs_path in failed_files:
        fail_time, fail_count = failed_files[abs_path]
        if fail_count >= MAX_FAILURES:
            logger.debug(f"Skipping {pdf_path.name} - exceeded max failures ({MAX_FAILURES})")
            return
        if time.time() - fail_time < FAILED_FILE_RETRY_DELAY:
            logger.debug(f"Skipping {pdf_path.name} - waiting before retry (failed {fail_count}x)")
            return

    logger.info(f"Checking: {pdf_path.name}")

    # Check if this PDF was already processed by us (has our metadata marker)
    if is_already_split(str(pdf_path)):
        logger.info(f"Skipping {pdf_path.name} - already split (has metadata marker)")
        return

    if not should_split_pdf(str(pdf_path), MIN_ASPECT_RATIO):
        logger.info(f"Skipping {pdf_path.name} - not a tall PDF")
        return

    logger.info(f"Processing: {pdf_path.name}")

    # Determine output path
    relative_path: Path | str = (
        pdf_path.relative_to(INPUT_DIR)
        if str(pdf_path).startswith(INPUT_DIR)
        else pdf_path.name
    )
    output_path = (Path(OUTPUT_DIR) / relative_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Check if input and output are the same file
    same_file = pdf_path == output_path

    # Use temp files to avoid partial writes
    temp_split = output_path.with_suffix('.tmp.pdf')
    temp_compressed = output_path.with_suffix('.compressed.pdf')

    try:
        success = split_pdf(str(pdf_path), str(temp_split))
    except Exception as e:
        logger.error(f"Exception processing {pdf_path.name}: {e}")
        success = False

    if success:
        # Apply compression if enabled
        if COMPRESSION != "none":
            logger.info(f"Compressing with '{COMPRESSION}' preset...")
            if compress_pdf(str(temp_split), str(temp_compressed), COMPRESSION):
                temp_split.unlink()
                final_temp = temp_compressed
            else:
                logger.warning("Compression failed, using uncompressed output")
                final_temp = temp_split
                if temp_compressed.exists():
                    temp_compressed.unlink()
        else:
            final_temp = temp_split

        # If same file, delete original before moving temp
        if same_file:
            pdf_path.unlink()
            logger.info(f"Replacing original: {pdf_path.name}")

        # Move temp to final location
        shutil.move(str(final_temp), str(output_path))

        # Mark as recently written to avoid re-processing
        recently_written[str(output_path)] = time.time()

        logger.info(f"Successfully split: {pdf_path.name} -> {output_path}")

        # Clear any previous failure tracking on success
        if abs_path in failed_files:
            del failed_files[abs_path]

        # Handle original file (only if not same file)
        if not same_file:
            if DELETE_ORIGINAL:
                pdf_path.unlink()
                logger.info(f"Deleted original: {pdf_path}")
            elif PROCESSED_DIR:
                processed_path = Path(PROCESSED_DIR) / relative_path
                processed_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(pdf_path), str(processed_path))
                logger.info(f"Moved original to: {processed_path}")
    else:
        # Track failure for retry limiting
        prev_count = failed_files.get(abs_path, (0, 0))[1]
        failed_files[abs_path] = (time.time(), prev_count + 1)
        logger.warning(f"Failed to process {pdf_path.name} (attempt {prev_count + 1}/{MAX_FAILURES})")

        # Clean up temp files on failure
        if temp_split.exists():
            temp_split.unlink()
        if temp_compressed.exists():
            temp_compressed.unlink()


class PDFHandler(FileSystemEventHandler):
    """Watchdog handler for new PDF files."""

    def __init__(self):
        self.processing = set()

    def on_created(self, event):
        if event.is_directory:
            return
        if event.src_path.lower().endswith('.pdf'):
            # Wait a bit for file to finish writing
            time.sleep(1)
            self._process_with_lock(event.src_path)

    def on_modified(self, event):
        if event.is_directory:
            return
        if event.src_path.lower().endswith('.pdf'):
            time.sleep(1)
            self._process_with_lock(event.src_path)

    def _process_with_lock(self, path):
        if path in self.processing:
            return
        self.processing.add(path)
        try:
            process_pdf(path)
        finally:
            self.processing.discard(path)


def process_existing_files():
    """Process any existing PDFs in the input directory."""
    logger.info(f"Scanning {INPUT_DIR} for existing PDFs...")
    input_path = Path(INPUT_DIR)

    for pdf_file in input_path.rglob("*.pdf"):
        process_pdf(str(pdf_file))

    for pdf_file in input_path.rglob("*.PDF"):
        process_pdf(str(pdf_file))


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully."""
    global shutdown_requested
    sig_name = signal.Signals(signum).name
    logger.info(f"Received {sig_name}, initiating graceful shutdown...")
    shutdown_requested = True


def main():
    global shutdown_requested

    # Register signal handlers for graceful shutdown
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    logger.info("=" * 50)
    logger.info("reMarkable PDF Splitter Starting")
    logger.info("=" * 50)
    logger.info(f"Input directory:  {INPUT_DIR}")
    logger.info(f"Output directory: {OUTPUT_DIR}")
    logger.info(f"Min aspect ratio: {MIN_ASPECT_RATIO}")
    logger.info(f"Target page height: {TARGET_PAGE_HEIGHT}px")
    logger.info(f"Min gap height: {MIN_GAP_HEIGHT}px")
    logger.info(f"Compression: {COMPRESSION} ({COMPRESSION_PRESETS.get(COMPRESSION, 'unknown')} DPI)")
    logger.info(f"Watch mode: {WATCH_MODE}")
    logger.info("=" * 50)

    # Ensure directories exist
    Path(INPUT_DIR).mkdir(parents=True, exist_ok=True)
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    if PROCESSED_DIR:
        Path(PROCESSED_DIR).mkdir(parents=True, exist_ok=True)

    # Process existing files first
    if PROCESS_EXISTING:
        process_existing_files()

    if not WATCH_MODE:
        logger.info("Watch mode disabled, exiting.")
        return

    # Start watching for new files
    logger.info(f"Watching {INPUT_DIR} for new PDFs...")
    event_handler = PDFHandler()
    observer = Observer()
    observer.schedule(event_handler, INPUT_DIR, recursive=True)
    observer.start()

    try:
        cleanup_counter = 0
        while not shutdown_requested:
            time.sleep(1)
            # Periodically clean up expired entries from recently_written
            cleanup_counter += 1
            if cleanup_counter >= 30:  # Every 30 seconds
                cleanup_counter = 0
                now = time.time()
                expired = [k for k, v in recently_written.items()
                           if now - v > RECENTLY_WRITTEN_TTL]
                for k in expired:
                    del recently_written[k]
    except KeyboardInterrupt:
        pass

    logger.info("Shutting down...")
    observer.stop()
    observer.join()
    logger.info("Shutdown complete.")


if __name__ == "__main__":
    main()
