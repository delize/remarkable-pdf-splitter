"""
Unit tests for the PDF splitter core functions.
"""

import os
import sys
from pathlib import Path

import pytest
from PIL import Image
import numpy as np

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from pdf_splitter import (
    find_best_splits,
    should_split_pdf,
    split_pdf,
)


class TestFindBestSplits:
    """Tests for the find_best_splits function."""

    def test_finds_splits_in_image_with_gaps(self, sample_image_with_gaps):
        """Should find split points at whitespace gaps."""
        splits, height = find_best_splits(
            str(sample_image_with_gaps),
            target_page_height=300,
            min_gap=25,
            whitespace_threshold=248
        )

        assert height == 1000
        assert len(splits) > 0, "Should find at least one split point"

        # Splits should be in whitespace regions
        # Our gaps are at: 100-149, 350-449, 700-749
        for split in splits:
            is_in_gap = (
                (100 <= split <= 149) or
                (350 <= split <= 449) or
                (700 <= split <= 749)
            )
            assert is_in_gap, f"Split at {split} is not in a whitespace gap"

    def test_no_splits_for_short_image(self, temp_dir):
        """Should return no splits for image shorter than target height."""
        img_path = temp_dir / "short.png"
        img = Image.new('L', (400, 200), 255)
        img.save(img_path)

        splits, height = find_best_splits(
            str(img_path),
            target_page_height=700,
            min_gap=25,
            whitespace_threshold=248
        )

        assert height == 200
        assert len(splits) == 0, "Should not split short images"

    def test_no_splits_for_solid_content(self, temp_dir):
        """Should return no splits for image with no whitespace gaps."""
        img_path = temp_dir / "solid.png"
        # Create solid gray image (no white gaps)
        img = Image.new('L', (400, 1000), 128)
        img.save(img_path)

        splits, height = find_best_splits(
            str(img_path),
            target_page_height=300,
            min_gap=25,
            whitespace_threshold=248
        )

        assert len(splits) == 0, "Should not split without whitespace gaps"

    def test_respects_min_gap_height(self, temp_dir):
        """Should ignore gaps smaller than min_gap_height."""
        img_path = temp_dir / "small_gaps.png"
        img = Image.new('L', (400, 500), 255)
        draw = Image.new('L', (400, 500), 255)

        # Create image with only 10px gaps (below default 25px threshold)
        arr = np.full((500, 400), 255, dtype=np.uint8)
        arr[0:100, :] = 50      # Content
        arr[100:110, :] = 255   # 10px gap (too small)
        arr[110:250, :] = 50    # Content
        arr[250:260, :] = 255   # 10px gap (too small)
        arr[260:500, :] = 50    # Content

        img = Image.fromarray(arr)
        img.save(img_path)

        splits, _ = find_best_splits(
            str(img_path),
            target_page_height=150,
            min_gap=25,  # Gaps are only 10px, should be ignored
            whitespace_threshold=248
        )

        assert len(splits) == 0, "Should ignore gaps smaller than min_gap"

    def test_prefers_larger_gaps(self, temp_dir):
        """When multiple gaps are available, should prefer larger ones."""
        img_path = temp_dir / "varied_gaps.png"

        arr = np.full((800, 400), 255, dtype=np.uint8)
        arr[0:150, :] = 50       # Content
        arr[150:180, :] = 255    # 30px gap
        arr[180:380, :] = 50     # Content
        arr[380:480, :] = 255    # 100px gap (larger)
        arr[480:800, :] = 50     # Content

        img = Image.fromarray(arr)
        img.save(img_path)

        splits, _ = find_best_splits(
            str(img_path),
            target_page_height=300,
            min_gap=25,
            whitespace_threshold=248
        )

        # Should prefer the larger gap at 380-480
        if len(splits) > 0:
            assert any(380 <= s <= 480 for s in splits), \
                "Should prefer splitting at larger gap"


class TestShouldSplitPdf:
    """Tests for the should_split_pdf function."""

    def test_returns_true_for_tall_pdf(self, sample_tall_pdf):
        """Should return True for PDFs with high aspect ratio."""
        result = should_split_pdf(str(sample_tall_pdf), min_aspect_ratio=2.0)
        assert result is True

    def test_returns_false_for_normal_pdf(self, sample_normal_pdf):
        """Should return False for PDFs with normal aspect ratio."""
        result = should_split_pdf(str(sample_normal_pdf), min_aspect_ratio=2.0)
        assert result is False

    def test_respects_custom_aspect_ratio(self, sample_tall_pdf):
        """Should respect custom min_aspect_ratio parameter."""
        # Our tall PDF is 3000/400 = 7.5 aspect ratio
        assert should_split_pdf(str(sample_tall_pdf), min_aspect_ratio=5.0) is True
        assert should_split_pdf(str(sample_tall_pdf), min_aspect_ratio=10.0) is False

    def test_handles_invalid_pdf_gracefully(self, temp_dir):
        """Should return False for invalid PDF files."""
        invalid_pdf = temp_dir / "invalid.pdf"
        invalid_pdf.write_text("not a real pdf")

        result = should_split_pdf(str(invalid_pdf), min_aspect_ratio=2.0)
        assert result is False

    def test_handles_missing_file_gracefully(self):
        """Should return False for non-existent files."""
        result = should_split_pdf("/nonexistent/path.pdf", min_aspect_ratio=2.0)
        assert result is False


class TestSplitPdf:
    """Tests for the split_pdf function."""

    def test_splits_tall_pdf_into_multiple_pages(self, sample_tall_pdf, temp_dir):
        """Should split a tall PDF into multiple pages."""
        output_path = temp_dir / "output.pdf"

        result = split_pdf(str(sample_tall_pdf), str(output_path))

        assert result is True
        assert output_path.exists()

        from pypdf import PdfReader
        reader = PdfReader(str(output_path))

        # Original is 3000px tall with 700px target = ~4-5 pages expected
        assert len(reader.pages) >= 3, "Should create multiple pages"
        assert len(reader.pages) <= 10, "Should not create too many pages"

    def test_output_pages_have_reasonable_dimensions(self, sample_tall_pdf, temp_dir):
        """Output pages should have reasonable aspect ratios."""
        output_path = temp_dir / "output.pdf"

        split_pdf(str(sample_tall_pdf), str(output_path))

        from pypdf import PdfReader
        reader = PdfReader(str(output_path))

        for i, page in enumerate(reader.pages):
            width = float(page.mediabox.width)
            height = float(page.mediabox.height)
            aspect_ratio = height / width

            # Each output page should have reasonable aspect ratio (not super tall)
            assert aspect_ratio < 3.0, \
                f"Page {i+1} aspect ratio {aspect_ratio:.2f} is too tall"

    def test_preserves_content_width(self, sample_tall_pdf, temp_dir):
        """Output pages should preserve the original content width."""
        from pypdf import PdfReader

        original_reader = PdfReader(str(sample_tall_pdf))
        original_width = float(original_reader.pages[0].mediabox.width)

        output_path = temp_dir / "output.pdf"
        split_pdf(str(sample_tall_pdf), str(output_path))

        output_reader = PdfReader(str(output_path))
        for page in output_reader.pages:
            output_width = float(page.mediabox.width)
            assert abs(output_width - original_width) < 1, \
                "Output width should match original"

    def test_handles_multi_page_input(self, multi_page_pdf, temp_dir):
        """Should handle PDFs with multiple pages correctly."""
        output_path = temp_dir / "output.pdf"

        result = split_pdf(str(multi_page_pdf), str(output_path))

        assert result is True
        assert output_path.exists()

    def test_returns_false_for_invalid_input(self, temp_dir):
        """Should return False for invalid input files."""
        invalid_pdf = temp_dir / "invalid.pdf"
        invalid_pdf.write_text("not a pdf")
        output_path = temp_dir / "output.pdf"

        result = split_pdf(str(invalid_pdf), str(output_path))

        assert result is False


class TestEnvironmentConfiguration:
    """Tests for environment variable configuration."""

    def test_default_values(self):
        """Verify default configuration values are sensible."""
        from pdf_splitter import (
            MIN_ASPECT_RATIO,
            TARGET_PAGE_HEIGHT,
            MIN_GAP_HEIGHT,
            WHITESPACE_THRESHOLD,
        )

        assert MIN_ASPECT_RATIO == 2.0
        assert TARGET_PAGE_HEIGHT == 700
        assert MIN_GAP_HEIGHT == 25
        assert 0 <= WHITESPACE_THRESHOLD <= 255
