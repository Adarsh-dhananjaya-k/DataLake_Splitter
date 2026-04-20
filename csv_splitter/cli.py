import argparse
from pathlib import Path

from .splitter import SplitterError, split_csv_by_size
from .utils import build_logger, parse_size


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Split very large CSV files by approximate output size while preserving the header "
            "in every part."
        ),
        epilog=(
            "Example: python data_splitter.py --input data_lake_dump.csv "
            "--output-dir output_chunks --max-size 1GB"
        ),
    )
    parser.add_argument("--input", required=True, help="Path to the input CSV file")
    parser.add_argument("--output-dir", required=True, help="Directory for split files")
    parser.add_argument(
        "--max-size",
        default="1GB",
        help="Maximum size per output file, e.g. 500MB, 1GB. Default: 1GB",
    )
    parser.add_argument("--encoding", default="utf-8", help="Input and output text encoding")
    parser.add_argument("--delimiter", default=",", help="Single-character CSV delimiter")
    parser.add_argument(
        "--log-every-bytes",
        default=None,
        help="Progress bar refresh interval by bytes read, e.g. 250MB",
    )
    parser.add_argument(
        "--log-every-rows",
        type=int,
        default=None,
        help="Progress bar refresh interval by row count",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable the in-place progress bar",
    )
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logger = build_logger()

    try:
        max_size_bytes = parse_size(args.max_size)
        log_every_bytes = parse_size(args.log_every_bytes) if args.log_every_bytes else None
        result = split_csv_by_size(
            input_path=Path(args.input),
            output_dir=Path(args.output_dir),
            max_size_bytes=max_size_bytes,
            encoding=args.encoding,
            delimiter=args.delimiter,
            logger=logger,
            log_every_bytes=log_every_bytes,
            log_every_rows=args.log_every_rows,
            show_progress=not args.no_progress,
        )
    except (SplitterError, OSError, ValueError) as exc:
        logger.error(str(exc))
        return 1

    logger.info(
        "Wrote %s file(s), %s row(s), %s oversized-row file(s)",
        result.file_count,
        result.row_count,
        len(result.oversized_row_files),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
