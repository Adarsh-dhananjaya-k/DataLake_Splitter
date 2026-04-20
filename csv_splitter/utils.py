import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Union


SIZE_UNITS = {
    "B": 1,
    "KB": 1024,
    "MB": 1024**2,
    "GB": 1024**3,
    "TB": 1024**4,
}


def parse_size(size_text: str) -> int:
    value = str(size_text).strip().upper()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([KMGTP]?B)?", value)
    if not match:
        raise ValueError(f"Invalid size value: {size_text!r}")

    amount = float(match.group(1))
    unit = match.group(2) or "B"
    size_bytes = int(amount * SIZE_UNITS[unit])
    if size_bytes <= 0:
        raise ValueError("Size must be greater than zero")
    return size_bytes


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{num_bytes} B"


def validate_input_file(input_path: Union[str, Path]) -> Path:
    path = Path(input_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Input file does not exist: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"Input path is not a file: {path}")
    return path


def ensure_output_dir(output_dir: Union[str, Path]) -> Path:
    path = Path(output_dir).expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    if not path.is_dir():
        raise NotADirectoryError(f"Output path is not a directory: {path}")
    if not path.exists():
        raise FileNotFoundError(f"Could not create output directory: {path}")
    return path


def build_logger(name: str = "csv_splitter") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


@dataclass
class ProgressState:
    current_bytes: int
    total_bytes: int
    row_count: int
    file_count: int


class ProgressBar:
    def __init__(self, stream=None, width: int = 30, enabled: bool = True):
        self.stream = stream or sys.stderr
        self.width = width
        self.enabled = enabled
        self._last_line = ""

    def update(self, state: ProgressState):
        if not self.enabled:
            return
        line = self._format(state)
        if line == self._last_line:
            return
        self.stream.write("\r" + line)
        self.stream.flush()
        self._last_line = line

    def finish(self, state: ProgressState):
        if not self.enabled:
            return
        self._last_line = ""
        self.update(state)
        self.stream.write("\n")
        self.stream.flush()

    def clear(self):
        if not self.enabled or not self._last_line:
            return
        blank = " " * len(self._last_line)
        self.stream.write("\r" + blank + "\r")
        self.stream.flush()
        self._last_line = ""

    def _format(self, state: ProgressState) -> str:
        total = max(state.total_bytes, 1)
        current = min(state.current_bytes, total)
        ratio = current / total
        filled = min(self.width, int(ratio * self.width))
        bar = "#" * filled + "-" * (self.width - filled)
        percent = ratio * 100
        return (
            f"[{bar}] {percent:6.2f}% "
            f"{format_size(current)} / {format_size(state.total_bytes)} "
            f"rows={state.row_count} files={state.file_count}"
        )
