"""
Pytest fixtures for PDF splitter tests.
"""

import os
import tempfile
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfWriter


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    tmp = tempfile.mkdtemp()
    yield Path(tmp)
    shutil.rmtree(tmp)


@pytest.fixture
def sample_tall_pdf(temp_dir):
    """
    Create a sample tall PDF that simulates a reMarkable export.
    Creates a PDF with multiple content sections separated by whitespace.
    """
    pdf_path = temp_dir / "tall_document.pdf"

    # Create a tall image with content blocks and whitespace gaps
    width = 400
    height = 3000  # Very tall - aspect ratio 7.5

    img = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(img)

    # Draw content blocks with gaps between them
    content_regions = [
        (50, 100, 350, 400),    # Block 1
        (50, 500, 350, 800),    # Block 2 (100px gap before)
        (50, 900, 350, 1200),   # Block 3 (100px gap before)
        (50, 1350, 350, 1650),  # Block 4 (150px gap before)
        (50, 1750, 350, 2050),  # Block 5 (100px gap before)
        (50, 2200, 350, 2500),  # Block 6 (150px gap before)
        (50, 2600, 350, 2900),  # Block 7 (100px gap before)
    ]

    for x1, y1, x2, y2 in content_regions:
        # Draw a filled rectangle to simulate handwritten content
        draw.rectangle([x1, y1, x2, y2], fill='lightgray', outline='black')
        # Add some "text" lines
        for line_y in range(y1 + 20, y2 - 20, 30):
            draw.line([(x1 + 10, line_y), (x2 - 10, line_y)], fill='black', width=2)

    # Save as PDF
    img.save(pdf_path, 'PDF', resolution=72)

    return pdf_path


@pytest.fixture
def sample_normal_pdf(temp_dir):
    """Create a normal aspect ratio PDF that should NOT be split."""
    pdf_path = temp_dir / "normal_document.pdf"

    # Standard letter-ish dimensions
    width = 400
    height = 500  # Aspect ratio 1.25

    img = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 50, 350, 450], fill='lightgray', outline='black')

    img.save(pdf_path, 'PDF', resolution=72)

    return pdf_path


@pytest.fixture
def sample_image_with_gaps(temp_dir):
    """Create a test image with known whitespace gaps for unit testing."""
    img_path = temp_dir / "test_image.png"

    width = 400
    height = 1000

    img = Image.new('L', (width, height), 255)  # White background (grayscale)
    draw = ImageDraw.Draw(img)

    # Draw dark content blocks - gaps will be the white space between
    # Gap analysis: 0-99 content, 100-149 gap (50px), 150-349 content,
    # 350-449 gap (100px), 450-699 content, 700-749 gap (50px), 750-999 content
    draw.rectangle([0, 0, width, 99], fill=100)      # Dark content
    # 100-149: 50px white gap
    draw.rectangle([0, 150, width, 349], fill=100)   # Dark content
    # 350-449: 100px white gap
    draw.rectangle([0, 450, width, 699], fill=100)   # Dark content
    # 700-749: 50px white gap
    draw.rectangle([0, 750, width, 999], fill=100)   # Dark content

    img.save(img_path)

    return img_path


@pytest.fixture
def multi_page_pdf(temp_dir):
    """Create a multi-page PDF with varying aspect ratios."""
    pdf_path = temp_dir / "multi_page.pdf"

    writer = PdfWriter()

    # Page 1: Tall (should split)
    img1 = Image.new('RGB', (400, 2000), 'white')
    draw1 = ImageDraw.Draw(img1)
    for y in range(100, 1900, 300):
        draw1.rectangle([50, y, 350, y + 200], fill='lightgray')

    # Page 2: Normal (should not split)
    img2 = Image.new('RGB', (400, 500), 'white')
    draw2 = ImageDraw.Draw(img2)
    draw2.rectangle([50, 50, 350, 450], fill='lightgray')

    # Save pages to temp files and combine
    page1_path = temp_dir / "page1.pdf"
    page2_path = temp_dir / "page2.pdf"

    img1.save(page1_path, 'PDF', resolution=72)
    img2.save(page2_path, 'PDF', resolution=72)

    from pypdf import PdfReader
    for path in [page1_path, page2_path]:
        reader = PdfReader(path)
        writer.add_page(reader.pages[0])

    with open(pdf_path, 'wb') as f:
        writer.write(f)

    return pdf_path


@pytest.fixture
def input_output_dirs(temp_dir):
    """Create input and output directories for integration tests."""
    input_dir = temp_dir / "input"
    output_dir = temp_dir / "output"
    processed_dir = temp_dir / "processed"

    input_dir.mkdir()
    output_dir.mkdir()
    processed_dir.mkdir()

    return {
        'input': input_dir,
        'output': output_dir,
        'processed': processed_dir,
    }
