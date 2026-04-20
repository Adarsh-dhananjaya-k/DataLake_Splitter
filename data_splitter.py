"""Command-line entrypoint for the CSV splitter.

Example:
    python data_splitter.py --input data_lake_dump.csv --output-dir output_chunks --max-size 1GB
"""

from csv_splitter.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
