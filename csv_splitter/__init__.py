"""Streaming CSV splitter package."""

from .splitter import SplitResult, SplitterError, split_csv_by_size

__all__ = ["SplitResult", "SplitterError", "split_csv_by_size"]
