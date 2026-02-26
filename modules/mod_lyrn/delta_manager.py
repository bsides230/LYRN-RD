import os
import json
import time
from datetime import datetime
from pathlib import Path
import uuid

try:
    from .file_lock import SimpleFileLock
except ImportError:
    from file_lock import SimpleFileLock

SCRIPT_DIR = Path(__file__).resolve().parent


class DeltaManager:
    """
    Manages the creation and storage of delta files for non-destructive updates.
    """
    def __init__(self, deltas_base_dir: str = None):
        self.base_dir = Path(deltas_base_dir) if deltas_base_dir else SCRIPT_DIR / "data" / "deltas"
        self.manifest_path = self.base_dir / "_manifest.json"
        self.manifest_lock = SimpleFileLock(self.base_dir / "_manifest.lock")
        self._ensure_base_dir()
        self._load_manifest()

    def _ensure_base_dir(self):
        """Ensures the base deltas directory exists."""
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _load_manifest(self):
        """Loads the manifest file or creates a new one."""
        with self.manifest_lock:
            if self.manifest_path.exists():
                try:
                    with open(self.manifest_path, 'r', encoding='utf-8') as f:
                        self.manifest = json.load(f)
                except json.JSONDecodeError:
                    print("Warning: Manifest file is corrupted. Creating a new one.")
                    self.manifest = {"deltas": []}
                    with open(self.manifest_path, 'w', encoding='utf-8') as f:
                        json.dump(self.manifest, f, indent=2)
            else:
                self.manifest = {"deltas": []}
                with open(self.manifest_path, 'w', encoding='utf-8') as f:
                    json.dump(self.manifest, f, indent=2)

    def _save_manifest(self):
        """Saves the manifest file with crash-safe writing."""
        with self.manifest_lock:
            temp_path = self.manifest_path.with_suffix(f".tmp.{uuid.uuid4().hex}")
            try:
                with open(temp_path, 'w', encoding='utf-8') as f:
                    json.dump(self.manifest, f, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(temp_path, self.manifest_path)
            except Exception as e:
                print(f"Error saving manifest: {e}")
                if temp_path.exists():
                    try:
                        os.remove(temp_path)
                    except OSError:
                        pass

    def create_delta(self, key: str, scope: str, target: str, op: str, path: str, value: str, value_mode: str = "RAW"):
        now = datetime.utcnow()
        date_path = self.base_dir / now.strftime("%Y/%m/%d")
        date_path.mkdir(parents=True, exist_ok=True)

        delta_id = f"delta_{now.strftime('%Y%m%dT%H%M%S%f')}_{uuid.uuid4().hex[:8]}"
        delta_filename = f"{delta_id}.txt"
        delta_filepath = date_path / delta_filename

        delta_content = f"DELTA|{key}|{scope}|{target}|{op}|{path}|{value_mode}|{value}"

        temp_filepath = delta_filepath.with_suffix(f".tmp.{uuid.uuid4().hex}")
        try:
            with open(temp_filepath, 'w', encoding='utf-8') as f:
                f.write(delta_content)
                f.flush()
                os.fsync(f.fileno())
            os.rename(temp_filepath, delta_filepath)

            print(f"Successfully created delta: {delta_filepath}")

            relative_path = delta_filepath.relative_to(self.base_dir).as_posix()
            self.manifest["deltas"].append(relative_path)
            self._save_manifest()

            return str(delta_filepath)

        except Exception as e:
            print(f"Error creating delta file: {e}")
            if temp_filepath.exists():
                os.remove(temp_filepath)
            return None

    def update_simple_delta(self, trait_name: str, formatted_string: str):
        self._load_manifest()
        if "simple_deltas" not in self.manifest:
            self.manifest["simple_deltas"] = {}

        self.manifest["simple_deltas"][trait_name] = formatted_string
        self._save_manifest()
        print(f"Updated simple delta for '{trait_name}'.")

    def get_delta_content(self) -> str:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        content = f"Current System Time: {timestamp}"

        return f"###DELTAS_START###\n{content}\n###DELTAS_END###"
