"""
Integration tests for the PDF splitter service.
"""

import os
import sys
import time
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent.parent))

from pdf_splitter import process_pdf, process_existing_files, PDFHandler


class TestProcessPdf:
    """Integration tests for process_pdf function."""

    def test_processes_tall_pdf_to_output_dir(self, sample_tall_pdf, input_output_dirs):
        """Should process a tall PDF and save to output directory."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        # Copy sample to input dir
        input_pdf = input_dir / "test.pdf"
        shutil.copy(sample_tall_pdf, input_pdf)

        # Mock environment variables
        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
            'DELETE_ORIGINAL': 'false',
        }):
            # Reload module to pick up new env vars
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)
            pdf_splitter.DELETE_ORIGINAL = False

            process_pdf(str(input_pdf))

        # Check output was created
        output_pdf = output_dir / "test.pdf"
        assert output_pdf.exists(), "Output PDF should be created"

        # Original should still exist (DELETE_ORIGINAL=false)
        assert input_pdf.exists(), "Original should not be deleted"

    def test_skips_normal_aspect_ratio_pdf(self, sample_normal_pdf, input_output_dirs):
        """Should skip PDFs that don't need splitting."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        input_pdf = input_dir / "normal.pdf"
        shutil.copy(sample_normal_pdf, input_pdf)

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)

            process_pdf(str(input_pdf))

        # Output should NOT be created for normal PDFs
        output_pdf = output_dir / "normal.pdf"
        assert not output_pdf.exists(), "Normal PDF should be skipped"

    def test_delete_original_option(self, sample_tall_pdf, input_output_dirs):
        """Should delete original when DELETE_ORIGINAL=true."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        input_pdf = input_dir / "delete_test.pdf"
        shutil.copy(sample_tall_pdf, input_pdf)

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
            'DELETE_ORIGINAL': 'true',
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)
            pdf_splitter.DELETE_ORIGINAL = True

            process_pdf(str(input_pdf))

        # Original should be deleted
        assert not input_pdf.exists(), "Original should be deleted"

        # Output should exist
        output_pdf = output_dir / "delete_test.pdf"
        assert output_pdf.exists(), "Output should exist"

    def test_move_to_processed_dir(self, sample_tall_pdf, input_output_dirs):
        """Should move original to processed dir when configured."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']
        processed_dir = input_output_dirs['processed']

        input_pdf = input_dir / "move_test.pdf"
        shutil.copy(sample_tall_pdf, input_pdf)

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
            'PROCESSED_DIR': str(processed_dir),
            'DELETE_ORIGINAL': 'false',
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)
            pdf_splitter.PROCESSED_DIR = str(processed_dir)
            pdf_splitter.DELETE_ORIGINAL = False

            process_pdf(str(input_pdf))

        # Original should be moved to processed
        assert not input_pdf.exists(), "Original should be moved"
        processed_pdf = processed_dir / "move_test.pdf"
        assert processed_pdf.exists(), "Should be in processed dir"

    def test_preserves_subdirectory_structure(self, sample_tall_pdf, input_output_dirs):
        """Should preserve subdirectory structure in output."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        # Create nested structure
        nested_dir = input_dir / "2024" / "notes"
        nested_dir.mkdir(parents=True)
        input_pdf = nested_dir / "meeting.pdf"
        shutil.copy(sample_tall_pdf, input_pdf)

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)

            process_pdf(str(input_pdf))

        # Output should preserve structure
        expected_output = output_dir / "2024" / "notes" / "meeting.pdf"
        assert expected_output.exists(), "Should preserve directory structure"

    def test_handles_non_pdf_files(self, temp_dir, input_output_dirs):
        """Should ignore non-PDF files."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        # Create a non-PDF file
        txt_file = input_dir / "notes.txt"
        txt_file.write_text("just some text")

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)

            # Should not raise an error
            process_pdf(str(txt_file))

        # No output should be created
        assert not (output_dir / "notes.txt").exists()
        assert not (output_dir / "notes.pdf").exists()


class TestProcessExistingFiles:
    """Tests for batch processing of existing files."""

    def test_processes_all_pdfs_in_directory(self, sample_tall_pdf, input_output_dirs):
        """Should process all existing PDFs in input directory."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        # Create multiple PDFs
        for name in ["doc1.pdf", "doc2.pdf", "doc3.pdf"]:
            shutil.copy(sample_tall_pdf, input_dir / name)

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)

            process_existing_files()

        # All should be processed
        for name in ["doc1.pdf", "doc2.pdf", "doc3.pdf"]:
            assert (output_dir / name).exists(), f"{name} should be processed"

    def test_handles_nested_directories(self, sample_tall_pdf, input_output_dirs):
        """Should recursively process PDFs in subdirectories."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        # Create nested structure
        (input_dir / "a").mkdir()
        (input_dir / "b" / "c").mkdir(parents=True)

        shutil.copy(sample_tall_pdf, input_dir / "root.pdf")
        shutil.copy(sample_tall_pdf, input_dir / "a" / "nested.pdf")
        shutil.copy(sample_tall_pdf, input_dir / "b" / "c" / "deep.pdf")

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)

            process_existing_files()

        assert (output_dir / "root.pdf").exists()
        assert (output_dir / "a" / "nested.pdf").exists()
        assert (output_dir / "b" / "c" / "deep.pdf").exists()


class TestPDFHandler:
    """Tests for the file system event handler."""

    def test_handler_processes_new_pdf(self, sample_tall_pdf, input_output_dirs):
        """Handler should process newly created PDF files."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)

            handler = PDFHandler()

            # Simulate file creation
            input_pdf = input_dir / "new_file.pdf"
            shutil.copy(sample_tall_pdf, input_pdf)

            # Create a mock event
            class MockEvent:
                def __init__(self):
                    self.is_directory = False
                    self.src_path = str(input_pdf)

            # Patch time.sleep to speed up test
            with patch('time.sleep'):
                handler.on_created(MockEvent())

        assert (output_dir / "new_file.pdf").exists()

    def test_handler_ignores_directories(self, input_output_dirs):
        """Handler should ignore directory creation events."""
        handler = PDFHandler()

        class MockEvent:
            def __init__(self):
                self.is_directory = True
                self.src_path = "/some/directory"

        # Should not raise an error
        handler.on_created(MockEvent())

    def test_handler_ignores_non_pdf_files(self, input_output_dirs):
        """Handler should ignore non-PDF files."""
        handler = PDFHandler()

        class MockEvent:
            def __init__(self):
                self.is_directory = False
                self.src_path = "/some/file.txt"

        # Should not raise an error
        handler.on_created(MockEvent())

    def test_handler_prevents_duplicate_processing(self, sample_tall_pdf, input_output_dirs):
        """Handler should prevent processing the same file twice simultaneously."""
        input_dir = input_output_dirs['input']
        output_dir = input_output_dirs['output']

        input_pdf = input_dir / "dupe_test.pdf"
        shutil.copy(sample_tall_pdf, input_pdf)

        with patch.dict(os.environ, {
            'INPUT_DIR': str(input_dir),
            'OUTPUT_DIR': str(output_dir),
        }):
            import pdf_splitter
            pdf_splitter.INPUT_DIR = str(input_dir)
            pdf_splitter.OUTPUT_DIR = str(output_dir)

            handler = PDFHandler()

            # Add to processing set
            handler.processing.add(str(input_pdf))

            class MockEvent:
                def __init__(self):
                    self.is_directory = False
                    self.src_path = str(input_pdf)

            # Should skip because already processing
            handler._process_with_lock(str(input_pdf))

            # File should still be in processing set (wasn't removed by skip)
            assert str(input_pdf) in handler.processing
