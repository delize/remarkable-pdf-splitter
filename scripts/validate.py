#!/usr/bin/env python3
"""
Validation script for reMarkable PDF Splitter.

Performs end-to-end validation by:
1. Generating test PDFs with known characteristics
2. Running the splitter on them
3. Validating the output meets expectations

Usage:
    python scripts/validate.py [--verbose] [--keep-files]
"""

import argparse
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw
from pypdf import PdfReader

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from pdf_splitter import find_best_splits, should_split_pdf, split_pdf


class ValidationError(Exception):
    """Raised when validation fails."""
    pass


def create_test_pdf(path: Path, height: int, width: int = 400,
                    num_sections: int = 5, gap_size: int = 100) -> dict:
    """
    Create a test PDF with known characteristics.

    Returns dict with metadata about the created PDF.
    """
    img = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(img)

    section_height = (height - (num_sections - 1) * gap_size) // num_sections
    sections = []

    y = 0
    for i in range(num_sections):
        # Draw content section
        section_end = y + section_height
        draw.rectangle([20, y + 10, width - 20, section_end - 10],
                      fill='lightgray', outline='black')
        # Add some lines to simulate text
        for line_y in range(y + 30, section_end - 30, 25):
            draw.line([(40, line_y), (width - 40, line_y)], fill='darkgray', width=2)

        sections.append({'start': y, 'end': section_end})
        y = section_end

        # Add gap (except after last section)
        if i < num_sections - 1:
            y += gap_size

    img.save(path, 'PDF', resolution=72)

    return {
        'path': path,
        'width': width,
        'height': height,
        'aspect_ratio': height / width,
        'num_sections': num_sections,
        'gap_size': gap_size,
        'sections': sections,
    }


def validate_should_split(verbose: bool = False) -> bool:
    """Validate the should_split_pdf function."""
    print("Validating should_split_pdf...")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        # Test 1: Tall PDF should be split
        tall_pdf = tmpdir / "tall.pdf"
        create_test_pdf(tall_pdf, height=2000, width=400)  # Aspect ratio 5.0

        if not should_split_pdf(str(tall_pdf), min_aspect_ratio=2.0):
            raise ValidationError("Tall PDF (AR=5.0) should be marked for splitting")
        if verbose:
            print("  [OK] Tall PDF correctly identified")

        # Test 2: Normal PDF should not be split
        normal_pdf = tmpdir / "normal.pdf"
        create_test_pdf(normal_pdf, height=500, width=400)  # Aspect ratio 1.25

        if should_split_pdf(str(normal_pdf), min_aspect_ratio=2.0):
            raise ValidationError("Normal PDF (AR=1.25) should NOT be marked for splitting")
        if verbose:
            print("  [OK] Normal PDF correctly skipped")

        # Test 3: Edge case at threshold
        edge_pdf = tmpdir / "edge.pdf"
        create_test_pdf(edge_pdf, height=800, width=400)  # Aspect ratio 2.0 exactly

        # At exactly 2.0, should NOT split (needs to be > 2.0)
        if should_split_pdf(str(edge_pdf), min_aspect_ratio=2.0):
            raise ValidationError("PDF at exactly threshold should NOT be split")
        if verbose:
            print("  [OK] Edge case at threshold handled correctly")

    print("  should_split_pdf: PASSED")
    return True


def validate_find_splits(verbose: bool = False) -> bool:
    """Validate the find_best_splits function."""
    print("Validating find_best_splits...")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        # Create test image with known gaps
        img_path = tmpdir / "test.png"
        height = 1000
        width = 400

        # Create image with 3 content blocks and 2 gaps of 80px each
        img = Image.new('L', (width, height), 255)
        draw = ImageDraw.Draw(img)

        # Content blocks
        draw.rectangle([0, 0, width, 280], fill=100)     # Block 1: 0-280
        # Gap: 280-360 (80px)
        draw.rectangle([0, 360, width, 640], fill=100)   # Block 2: 360-640
        # Gap: 640-720 (80px)
        draw.rectangle([0, 720, width, 1000], fill=100)  # Block 3: 720-1000

        img.save(img_path)

        splits, detected_height = find_best_splits(
            str(img_path),
            target_page_height=300,
            min_gap=25,
            whitespace_threshold=248
        )

        # Validate height detection
        if detected_height != height:
            raise ValidationError(f"Height mismatch: expected {height}, got {detected_height}")
        if verbose:
            print(f"  [OK] Height correctly detected as {height}")

        # Validate splits are in gap regions
        gap_regions = [(280, 360), (640, 720)]
        for split in splits:
            in_gap = any(start <= split <= end for start, end in gap_regions)
            if not in_gap:
                raise ValidationError(f"Split at {split} is not in a gap region")
        if verbose:
            print(f"  [OK] {len(splits)} splits found in correct gap regions: {splits}")

    print("  find_best_splits: PASSED")
    return True


def validate_split_pdf(verbose: bool = False) -> bool:
    """Validate the split_pdf function end-to-end."""
    print("Validating split_pdf...")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        # Create a tall PDF with 6 sections
        input_pdf = tmpdir / "input.pdf"
        _metadata = create_test_pdf(
            input_pdf,
            height=3000,
            width=400,
            num_sections=6,
            gap_size=100
        )

        output_pdf = tmpdir / "output.pdf"

        # Run splitter
        result = split_pdf(str(input_pdf), str(output_pdf))

        if not result:
            raise ValidationError("split_pdf returned False")
        if verbose:
            print("  [OK] split_pdf returned True")

        if not output_pdf.exists():
            raise ValidationError("Output PDF was not created")
        if verbose:
            print("  [OK] Output PDF created")

        # Validate output
        reader = PdfReader(str(output_pdf))
        num_pages = len(reader.pages)

        if num_pages < 3:
            raise ValidationError(f"Expected at least 3 pages, got {num_pages}")
        if verbose:
            print(f"  [OK] Output has {num_pages} pages")

        # Check page dimensions
        original_width = 400 * 72 / 72  # PDF points at 72 DPI
        for i, page in enumerate(reader.pages):
            page_width = float(page.mediabox.width)
            page_height = float(page.mediabox.height)
            aspect_ratio = page_height / page_width

            if abs(page_width - original_width) > 5:
                raise ValidationError(
                    f"Page {i+1} width {page_width} doesn't match original {original_width}"
                )

            if aspect_ratio > 3.0:
                raise ValidationError(
                    f"Page {i+1} aspect ratio {aspect_ratio:.2f} is too tall"
                )

        if verbose:
            print("  [OK] All output pages have valid dimensions")

    print("  split_pdf: PASSED")
    return True


def validate_docker_build(verbose: bool = False) -> bool:
    """Validate that the Docker image builds successfully."""
    print("Validating Docker build...")

    import subprocess

    try:
        result = subprocess.run(
            ["docker", "compose", "build"],
            capture_output=True,
            text=True,
            timeout=300,
            cwd=Path(__file__).parent.parent
        )

        if result.returncode != 0:
            if verbose:
                print(f"  Docker build stderr: {result.stderr}")
            raise ValidationError(f"Docker build failed with code {result.returncode}")

        if verbose:
            print("  [OK] Docker image built successfully")

        print("  Docker build: PASSED")
        return True

    except FileNotFoundError:
        print("  Docker build: SKIPPED (docker not available)")
        return True
    except subprocess.TimeoutExpired as e:
        raise ValidationError("Docker build timed out") from e


def validate_container_health(verbose: bool = False) -> bool:
    """Validate that the container starts and passes health checks."""
    print("Validating container health...")

    import subprocess
    import time

    project_dir = Path(__file__).parent.parent

    try:
        # Start container
        subprocess.run(
            ["docker", "compose", "up", "-d"],
            capture_output=True,
            timeout=60,
            cwd=project_dir
        )

        # Wait for health check
        time.sleep(5)

        # Check health
        result = subprocess.run(
            ["docker", "inspect", "--format={{.State.Health.Status}}",
             "remarkable-pdf-splitter"],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=project_dir
        )

        health_status = result.stdout.strip()
        if verbose:
            print(f"  Container health status: {health_status}")

        # Stop container
        subprocess.run(
            ["docker", "compose", "down"],
            capture_output=True,
            timeout=30,
            cwd=project_dir
        )

        if health_status not in ["healthy", "starting"]:
            raise ValidationError(f"Container unhealthy: {health_status}")

        print("  Container health: PASSED")
        return True

    except FileNotFoundError:
        print("  Container health: SKIPPED (docker not available)")
        return True
    except subprocess.TimeoutExpired as e:
        # Clean up
        subprocess.run(["docker", "compose", "down"], cwd=project_dir)
        raise ValidationError("Container health check timed out") from e


def main():
    parser = argparse.ArgumentParser(description="Validate PDF Splitter")
    parser.add_argument("--verbose", "-v", action="store_true",
                       help="Show detailed output")
    parser.add_argument("--skip-docker", action="store_true",
                       help="Skip Docker-related validations")
    args = parser.parse_args()

    print("=" * 50)
    print("reMarkable PDF Splitter Validation")
    print("=" * 50)
    print()

    validations = [
        ("should_split_pdf", validate_should_split),
        ("find_best_splits", validate_find_splits),
        ("split_pdf", validate_split_pdf),
    ]

    if not args.skip_docker:
        validations.extend([
            ("Docker build", validate_docker_build),
            ("Container health", validate_container_health),
        ])

    results = []
    for name, validator in validations:
        try:
            validator(verbose=args.verbose)
            results.append((name, True, None))
        except ValidationError as e:
            results.append((name, False, str(e)))
            print(f"  {name}: FAILED - {e}")
        except Exception as e:
            results.append((name, False, str(e)))
            print(f"  {name}: ERROR - {e}")

    print()
    print("=" * 50)
    print("Summary")
    print("=" * 50)

    passed = sum(1 for _, ok, _ in results if ok)
    failed = len(results) - passed

    for name, ok, error in results:
        status = "PASSED" if ok else f"FAILED: {error}"
        print(f"  {name}: {status}")

    print()
    print(f"Total: {passed}/{len(results)} passed")

    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
