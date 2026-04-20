import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import List

from .utils import (
    ProgressBar,
    ProgressState,
    build_logger,
    ensure_output_dir,
    format_size,
    validate_input_file,
)


class SplitterError(Exception):
    """Raised when the CSV splitter cannot process the input safely."""


@dataclass
class SplitResult:
    file_count: int
    row_count: int
    bytes_processed: int
    output_files: List[Path]
    oversized_row_files: List[Path]


class _CountingRaw(io.RawIOBase):
    def __init__(self, raw_file):
        self._raw_file = raw_file
        self.bytes_read = 0

    def readable(self):
        return True

    def seekable(self):
        return self._raw_file.seekable()

    def tell(self):
        return self._raw_file.tell()

    def seek(self, offset, whence=io.SEEK_SET):
        return self._raw_file.seek(offset, whence)

    def fileno(self):
        return self._raw_file.fileno()

    def close(self):
        return self._raw_file.close()

    @property
    def closed(self):
        return self._raw_file.closed

    def read(self, size=-1):
        data = self._raw_file.read(size)
        self.bytes_read += len(data)
        return data

    def readinto(self, b):
        count = self._raw_file.readinto(b)
        if count is None:
            return None
        self.bytes_read += count
        return count


class _PartWriter:
    def __init__(self, path: Path, encoding: str, delimiter: str, header: List[str]):
        self.path = path
        self.encoding = encoding
        self.delimiter = delimiter
        self.data_rows = 0
        self.binary_file = path.open("wb")
        self.text_file = io.TextIOWrapper(
            self.binary_file,
            encoding=encoding,
            newline="",
            write_through=True,
        )
        self.writer = csv.writer(self.text_file, delimiter=delimiter, lineterminator="\n")
        header_bytes = _serialize_row(header, self.delimiter, self.encoding)
        self.writer.writerow(header)
        self.size_bytes = len(header_bytes)

    def write_data_row(self, row: List[str]) -> int:
        row_bytes = _serialize_row(row, self.delimiter, self.encoding)
        self.writer.writerow(row)
        self.data_rows += 1
        self.size_bytes += len(row_bytes)
        return len(row_bytes)

    def close(self):
        try:
            self.text_file.flush()
        finally:
            self.text_file.detach()
            self.binary_file.close()


def _serialize_row(row: List[str], delimiter: str, encoding: str) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
    writer.writerow(row)
    return buffer.getvalue().encode(encoding)


def split_csv_by_size(
    input_path,
    output_dir,
    max_size_bytes,
    encoding="utf-8",
    delimiter=",",
    logger=None,
    log_every_bytes=None,
    log_every_rows=None,
    show_progress=True,
) -> SplitResult:
    input_file = validate_input_file(input_path)
    output_path = ensure_output_dir(output_dir)
    if max_size_bytes <= 0:
        raise ValueError("max_size_bytes must be greater than zero")
    if len(delimiter) != 1:
        raise ValueError("Delimiter must be exactly one character")
    if log_every_rows is not None and log_every_rows <= 0:
        raise ValueError("log_every_rows must be greater than zero")

    logger = logger or build_logger()
    input_size = input_file.stat().st_size
    progress_bytes = log_every_bytes if log_every_bytes is not None else 512 * 1024 * 1024
    next_log_bytes = progress_bytes if progress_bytes > 0 else None
    progress_bar = ProgressBar(enabled=show_progress)
    output_files: List[Path] = []
    oversized_row_files: List[Path] = []
    row_count = 0

    def make_part_path(index: int) -> Path:
        return output_path / f"{input_file.stem}_part_{index:04d}{input_file.suffix or '.csv'}"

    raw_file = input_file.open("rb")
    counting_raw = _CountingRaw(raw_file)
    buffered_reader = io.BufferedReader(counting_raw)
    text_reader = io.TextIOWrapper(buffered_reader, encoding=encoding, newline="")

    try:
        reader = csv.reader(text_reader, delimiter=delimiter, strict=True)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise SplitterError(f"Input file is empty: {input_file}") from exc
        except UnicodeDecodeError as exc:
            raise SplitterError(
                f"Could not decode {input_file} using encoding {encoding}: {exc}"
            ) from exc
        except csv.Error as exc:
            raise SplitterError(f"Failed to read CSV header from {input_file}: {exc}") from exc

        part_index = 1
        header_bytes = len(_serialize_row(header, delimiter, encoding))
        if header_bytes > max_size_bytes:
            progress_bar.clear()
            logger.warning(
                "Header size %s exceeds target part size %s. Output files will exceed the limit.",
                format_size(header_bytes),
                format_size(max_size_bytes),
            )

        current_part = _PartWriter(make_part_path(part_index), encoding, delimiter, header)
        output_files.append(current_part.path)
        progress_bar.clear()
        logger.info("Created output file %s", current_part.path)

        for row in reader:
            row_as_text = [str(value) for value in row]
            row_bytes = _serialize_row(row_as_text, delimiter, encoding)
            projected_size = current_part.size_bytes + len(row_bytes)

            if current_part.data_rows > 0 and projected_size > max_size_bytes:
                current_part.close()
                part_index += 1
                current_part = _PartWriter(make_part_path(part_index), encoding, delimiter, header)
                output_files.append(current_part.path)
                progress_bar.clear()
                logger.info("Created output file %s", current_part.path)
                projected_size = current_part.size_bytes + len(row_bytes)

            if current_part.data_rows == 0 and projected_size > max_size_bytes:
                oversized_row_files.append(current_part.path)
                progress_bar.clear()
                logger.warning(
                    "Row %s exceeds target part size and will be written alone to %s",
                    row_count + 1,
                    current_part.path,
                )

            current_part.write_data_row(row_as_text)
            row_count += 1

            bytes_processed = min(counting_raw.bytes_read, input_size)
            state = ProgressState(
                current_bytes=bytes_processed,
                total_bytes=input_size,
                row_count=row_count,
                file_count=len(output_files),
            )
            if log_every_rows and row_count % log_every_rows == 0:
                progress_bar.update(state)
            elif next_log_bytes is not None and bytes_processed >= next_log_bytes:
                progress_bar.update(state)
                while next_log_bytes is not None and bytes_processed >= next_log_bytes:
                    next_log_bytes += progress_bytes

        current_part.close()
        progress_bar.finish(
            ProgressState(
                current_bytes=input_size,
                total_bytes=input_size,
                row_count=row_count,
                file_count=len(output_files),
            )
        )
    except UnicodeDecodeError as exc:
        progress_bar.clear()
        raise SplitterError(
            f"Could not decode {input_file} using encoding {encoding}: {exc}"
        ) from exc
    except csv.Error as exc:
        progress_bar.clear()
        line_num = getattr(locals().get("reader"), "line_num", "unknown")
        raise SplitterError(f"Malformed CSV near input line {line_num}: {exc}") from exc
    finally:
        try:
            text_reader.close()
        finally:
            buffered_reader.close()
            raw_file.close()

    result = SplitResult(
        file_count=len(output_files),
        row_count=row_count,
        bytes_processed=input_size,
        output_files=output_files,
        oversized_row_files=oversized_row_files,
    )
    progress_bar.clear()
    logger.info(
        "Completed split: %s rows into %s files from %s",
        result.row_count,
        result.file_count,
        input_file,
    )
    return result
