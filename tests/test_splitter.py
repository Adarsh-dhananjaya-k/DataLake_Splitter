import csv
import io
import logging
import shutil
import subprocess
import sys
import unittest
import uuid
from pathlib import Path

from csv_splitter import SplitterError, split_csv_by_size
from csv_splitter.utils import ProgressBar, ProgressState, parse_size


class SplitterTests(unittest.TestCase):
    def setUp(self):
        self.repo_root = Path(__file__).resolve().parents[1]
        self.test_root = self.repo_root / ".test_tmp"
        self.test_root.mkdir(exist_ok=True)
        self.root = self.test_root / f"case_{uuid.uuid4().hex}"
        self.root.mkdir()
        self.output_dir = self.root / "parts"
        self.output_dir.mkdir()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _write_csv(self, path: Path, rows, delimiter=","):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter=delimiter, lineterminator="\n")
            writer.writerows(rows)

    def _build_logger(self):
        stream = io.StringIO()
        logger = logging.getLogger(f"csv_splitter.test.{id(self)}")
        logger.handlers.clear()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        return logger, stream

    def test_split_repeats_header_and_preserves_rows(self):
        input_path = self.root / "sample.csv"
        rows = [
            ["id", "name"],
            ["1", "alice"],
            ["2", "bob"],
            ["3", "carol"],
            ["4", "dave"],
        ]
        self._write_csv(input_path, rows)

        result = split_csv_by_size(
            input_path=input_path,
            output_dir=self.output_dir,
            max_size_bytes=24,
            log_every_bytes=0,
        )

        self.assertGreater(result.file_count, 1)
        for part in result.output_files:
            with part.open("r", encoding="utf-8", newline="") as handle:
                part_rows = list(csv.reader(handle))
            self.assertEqual(part_rows[0], rows[0])

        flattened = []
        for part in result.output_files:
            with part.open("r", encoding="utf-8", newline="") as handle:
                flattened.extend(list(csv.reader(handle))[1:])
        self.assertEqual(flattened, rows[1:])

    def test_quoted_newlines_are_preserved(self):
        input_path = self.root / "multiline.csv"
        rows = [
            ["id", "notes"],
            ["1", "first line\nsecond line"],
            ["2", "plain text"],
            ["3", "another\nmultiline\nvalue"],
        ]
        self._write_csv(input_path, rows)

        result = split_csv_by_size(
            input_path=input_path,
            output_dir=self.output_dir,
            max_size_bytes=45,
            log_every_bytes=0,
        )

        reconstructed = [rows[0]]
        for part in result.output_files:
            with part.open("r", encoding="utf-8", newline="") as handle:
                reconstructed.extend(list(csv.reader(handle))[1:])
        self.assertEqual(reconstructed, rows)

    def test_oversized_row_is_written_alone_with_warning(self):
        input_path = self.root / "oversized.csv"
        rows = [
            ["id", "payload"],
            ["1", "small"],
            ["2", "x" * 100],
            ["3", "small-again"],
        ]
        self._write_csv(input_path, rows)
        logger, stream = self._build_logger()

        result = split_csv_by_size(
            input_path=input_path,
            output_dir=self.output_dir,
            max_size_bytes=40,
            logger=logger,
            log_every_bytes=0,
        )

        self.assertEqual(len(result.oversized_row_files), 1)
        self.assertIn("written alone", stream.getvalue())
        oversized_part = result.oversized_row_files[0]
        with oversized_part.open("r", encoding="utf-8", newline="") as handle:
            part_rows = list(csv.reader(handle))
        self.assertEqual(part_rows[1], rows[2])
        self.assertEqual(len(part_rows), 2)

    def test_malformed_csv_raises_splitter_error(self):
        input_path = self.root / "bad.csv"
        input_path.write_text('id,name\n1,"broken\n', encoding="utf-8")

        with self.assertRaises(SplitterError):
            split_csv_by_size(
                input_path=input_path,
                output_dir=self.output_dir,
                max_size_bytes=parse_size("1MB"),
                log_every_bytes=0,
            )

    def test_empty_input_raises_splitter_error(self):
        input_path = self.root / "empty.csv"
        input_path.write_text("", encoding="utf-8")

        with self.assertRaises(SplitterError):
            split_csv_by_size(
                input_path=input_path,
                output_dir=self.output_dir,
                max_size_bytes=parse_size("1MB"),
                log_every_bytes=0,
            )

    def test_header_only_creates_one_output_file(self):
        input_path = self.root / "header_only.csv"
        self._write_csv(input_path, [["id", "name"]])

        result = split_csv_by_size(
            input_path=input_path,
            output_dir=self.output_dir,
            max_size_bytes=parse_size("1MB"),
            log_every_bytes=0,
        )

        self.assertEqual(result.file_count, 1)
        self.assertEqual(result.row_count, 0)
        with result.output_files[0].open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(rows, [["id", "name"]])

    def test_cli_returns_nonzero_for_missing_file(self):
        process = subprocess.run(
            [
                sys.executable,
                "data_splitter.py",
                "--input",
                str(self.root / "missing.csv"),
                "--output-dir",
                str(self.output_dir),
            ],
            cwd=self.repo_root,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(process.returncode, 0)
        self.assertIn("does not exist", process.stderr + process.stdout)

    def test_cli_returns_nonzero_for_invalid_size(self):
        input_path = self.root / "sample.csv"
        self._write_csv(input_path, [["id", "name"], ["1", "alice"]])

        process = subprocess.run(
            [
                sys.executable,
                "data_splitter.py",
                "--input",
                str(input_path),
                "--output-dir",
                str(self.output_dir),
                "--max-size",
                "abc",
            ],
            cwd=self.repo_root,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(process.returncode, 0)
        self.assertIn("Invalid size value", process.stderr + process.stdout)

    def test_progress_bar_renders_percentage(self):
        stream = io.StringIO()
        progress_bar = ProgressBar(stream=stream)
        progress_bar.update(
            ProgressState(current_bytes=50, total_bytes=100, row_count=10, file_count=2)
        )
        rendered = stream.getvalue()

        self.assertIn("50.00%", rendered)
        self.assertIn("rows=10", rendered)
        self.assertIn("files=2", rendered)


if __name__ == "__main__":
    unittest.main()
