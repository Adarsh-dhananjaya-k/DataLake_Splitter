import os
import csv
import random
import string
from datetime import datetime

def random_string(length=10):
    return ''.join(random.choices(string.ascii_letters, k=length))

def generate_large_csv(file_path, target_size_gb=3):
    target_size_bytes = target_size_gb * 1024 * 1024 * 1024
    
    with open(file_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # Header
        header = ["id", "name", "email", "country", "salary", "timestamp"]
        writer.writerow(header)

        row_count = 0
        
        while True:
            row = [
                row_count,
                random_string(8),
                f"{random_string(5)}@example.com",
                random.choice(["India", "USA", "UK", "Germany", "Canada"]),
                round(random.uniform(30000, 150000), 2),
                datetime.now().isoformat()
            ]

            writer.writerow(row)
            row_count += 1

            # Check file size every 10k rows (performance optimization)
            if row_count % 10000 == 0:
                size = os.path.getsize(file_path)
                print(f"Rows: {row_count}, Size: {size / (1024**3):.2f} GB")

                if size >= target_size_bytes:
                    break

    print(f"\nDone! Generated file: {file_path}")
    print(f"Total rows: {row_count}")
    print(f"Final size: {os.path.getsize(file_path) / (1024**3):.2f} GB")

# Run
generate_large_csv("data_lake_dump.csv", target_size_gb=3)