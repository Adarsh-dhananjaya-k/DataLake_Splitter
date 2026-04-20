# CSV Splitter

A streaming Python tool for splitting large CSV files into smaller parts by approximate file size.

It is designed for large inputs, including multi-GB files, without loading the full dataset into memory.

## Features

- Streams input row by row
- Splits by configurable output size, default `1GB`
- Repeats the CSV header in every output file
- Handles quoted CSV fields and embedded newlines correctly
- Shows an in-place progress bar for long-running jobs
- Reports malformed CSV, decode failures, and invalid CLI arguments clearly
- Writes oversized rows into their own output file with a warning

## Requirements

- Python 3.9 or newer
- No third-party packages are required



## GitHub Prep

The repository includes a `.gitignore` for:

- virtual environments
- test scratch data
- split output folders
- generated large CSV files
- common editor and OS files

## Project Structure

```text
data_splitter.py          # Thin CLI entrypoint
csv_splitter/
  cli.py                  # Argument parsing and CLI execution
  splitter.py             # Streaming split implementation
  utils.py                # Size parsing, validation, logging helpers
tests/
  test_splitter.py        # Standard-library test suite
```

## Usage

Basic usage:

```bash
python data_splitter.py --input data_lake_dump.csv --output-dir output_chunks --max-size 1GB
```

With custom encoding and progress bar refresh interval:

```bash
python data_splitter.py ^
  --input data_lake_dump.csv ^
  --output-dir output_chunks ^
  --max-size 500MB ^
  --encoding utf-8 ^
  --delimiter , ^
  --log-every-bytes 250MB
```

Row-based progress bar refresh:

```bash
python data_splitter.py --input data_lake_dump.csv --output-dir output_chunks --log-every-rows 1000000
```

Disable the progress bar:

```bash
python data_splitter.py --input data_lake_dump.csv --output-dir output_chunks --no-progress
```

## CLI Options

- `--input`: Path to the source CSV file
- `--output-dir`: Directory where split files will be written
- `--max-size`: Maximum size per output file, such as `500MB` or `1GB`
- `--encoding`: Text encoding for reading and writing, default `utf-8`
- `--delimiter`: Single-character CSV delimiter, default `,`
- `--log-every-bytes`: Progress bar refresh interval by bytes read
- `--log-every-rows`: Progress bar refresh interval by row count
- `--no-progress`: Disable the in-place progress bar

## Output Behavior

- Output files are named like `input_part_0001.csv`, `input_part_0002.csv`, and so on
- The header row is copied into every split file
- Splitting is size-based, not row-count-based
- If a single data row is larger than the configured max size, it is written alone to one output file and the tool logs a warning

## Error Handling

The tool returns a non-zero exit code for failures such as:

- missing input file
- invalid output size values
- unsupported delimiter values
- encoding or decode errors
- malformed CSV input
- empty CSV input

## Running Tests

```bash
python -m unittest discover -s tests -v
```
