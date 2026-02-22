import shutil
import os
import zipfile
from pathlib import Path

SOURCE_DIR = Path("packages/lyrn")
OUTPUT_DIR = Path("installables/mdpk")
OUTPUT_FILE = OUTPUT_DIR / "lyrn.mdpk"

def build():
    if not SOURCE_DIR.exists():
        print(f"Source directory {SOURCE_DIR} not found.")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Remove existing
    if OUTPUT_FILE.exists():
        OUTPUT_FILE.unlink()

    print(f"Building {OUTPUT_FILE} from {SOURCE_DIR}...")

    # Create zip
    shutil.make_archive(str(OUTPUT_FILE.with_suffix('')), 'zip', SOURCE_DIR)

    # Rename .zip to .mdpk
    zip_path = OUTPUT_FILE.with_suffix('.zip')
    if zip_path.exists():
        zip_path.rename(OUTPUT_FILE)

    print("Build complete.")

if __name__ == "__main__":
    build()
