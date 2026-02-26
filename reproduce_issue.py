
import os
from pathlib import Path

# Simulate environment
LYRN_AI_ROOT = Path("/app/modules/mod_lyrn")
models_dir_conf = "data/models"
# SettingsManager resolves this to absolute path
models_dir_abs = LYRN_AI_ROOT / models_dir_conf

# Case causing failure: User provides relative path including the models dir
model_path_str = "data/models/test_model.gguf"

# Setup dummy file structure
dummy_model_path = LYRN_AI_ROOT / model_path_str
dummy_model_path.parent.mkdir(parents=True, exist_ok=True)
dummy_model_path.touch()

print(f"Created dummy model at: {dummy_model_path}")

# api.py Logic
print("\n--- api.py Logic ---")
resolved_api = Path(model_path_str) if Path(model_path_str).is_absolute() else LYRN_AI_ROOT / model_path_str
print(f"Check 1 (Root join): {resolved_api} -> {resolved_api.exists()}")

if not resolved_api.exists():
    models_dir_path = Path(models_dir_abs) if Path(models_dir_abs).is_absolute() else LYRN_AI_ROOT / models_dir_abs
    resolved_alt = models_dir_path / model_path_str
    print(f"Check 2 (Models dir join): {resolved_alt} -> {resolved_alt.exists()}")
    if resolved_alt.exists():
        resolved_api = resolved_alt

if not resolved_api.exists():
    print("API Logic FAILED: Model file not found")
else:
    print(f"API Logic SUCCEEDED: Found at {resolved_api}")

# model_runner.py Logic (simplified/extracted)
print("\n--- model_runner.py Logic ---")
resolved_runner = None
settings_models_dir = models_dir_conf # This comes from settings before resolution usually, or after?
# In model_runner.py: models_dir = settings.get("paths", {}).get("models", "models")
# SettingsManager in runner also resolves paths. So let's assume it is absolute.
settings_models_dir = str(models_dir_abs)

# 1. Check absolute
if os.path.isabs(model_path_str) and os.path.exists(model_path_str):
    resolved_runner = model_path_str

# 2. Check relative to configured models dir (with smart join)
if not resolved_runner:
    clean_model_path = model_path_str
    # settings_models_dir is absolute here
    # model_path_str is "data/models/test_model.gguf"
    # settings_models_dir is "/app/modules/mod_lyrn/data/models"

    # model_runner.py checks: if models_dir and model_path_setting.startswith(models_dir):
    # But models_dir might be absolute. model_path_setting might be relative.
    # They won't startswith unless both are relative or both absolute.

    # Wait, in model_runner.py:
    # models_dir = settings.get("paths", {}).get("models", "models")
    # If SettingsManager runs, models_dir is ABSOLUTE.

    # If model_path_str is relative "data/models/...", it does NOT start with "/app/..."

    # So the "smart join" logic in runner:
    # clean_model_path = os.path.join(models_dir, model_path_setting)
    # -> /app/.../data/models/data/models/... -> Fail.

    # So how does model_runner.py succeed?

    # 3. Check relative to CWD directly (legacy behavior)
    # if os.path.exists(model_path_setting): resolved_path = os.path.abspath(model_path_setting)
    # CWD is LYRN_AI_ROOT.
    # os.path.exists("data/models/test_model.gguf") -> True!

    pass

# Re-simulating runner logic properly
cwd = str(LYRN_AI_ROOT)
os.chdir(cwd)

resolved_runner = None

# Check absolute
if os.path.isabs(model_path_str) and os.path.exists(model_path_str):
    resolved_runner = model_path_str

# Check relative to configured models dir
if not resolved_runner:
    clean_model_path = model_path_str
    # Runner logic:
    # if models_dir and model_path_setting.startswith(models_dir): ...
    # models_dir is absolute path string here. model_path_str is relative.
    # startswith is False.

    p = os.path.join(settings_models_dir, model_path_str)
    # /app/modules/mod_lyrn/data/models/data/models/test_model.gguf
    if os.path.exists(p):
        resolved_runner = p

# Check relative to CWD directly
if not resolved_runner:
    if os.path.exists(model_path_str):
         resolved_runner = os.path.abspath(model_path_str)
         print(f"Runner Logic: Found via CWD check: {resolved_runner}")

if resolved_runner:
    print(f"Runner Logic SUCCEEDED: Found at {resolved_runner}")
else:
    print("Runner Logic FAILED")

# Cleanup
if dummy_model_path.exists():
    dummy_model_path.unlink()
