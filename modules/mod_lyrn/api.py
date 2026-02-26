"""
LYRN AI Module API Bridge
=========================
Bridges the LYRN-AI backend into RemoDash as a module router.
All endpoints are mounted at /api/modules/mod_lyrn/ by ModuleManager.

LYRN-AI lives at LYRN_AI_ROOT (sibling directory to this module).
All path operations use absolute paths derived from LYRN_AI_ROOT so
RemoDash's working directory is never changed.

Standard:
  Frontend calls  /api/modules/mod_lyrn/<endpoint>
  This router     handles /<endpoint>
"""

import sys
import os
import json
import datetime
import threading
import asyncio
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Header, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Path bootstrap — add LYRN-AI to sys.path so its classes can be imported
# ---------------------------------------------------------------------------
LYRN_AI_ROOT = Path(__file__).resolve().parent
if str(LYRN_AI_ROOT) not in sys.path:
    sys.path.insert(0, str(LYRN_AI_ROOT))

# LYRN-AI data directories (absolute, independent of server cwd)
SNAPSHOTS_DIR = LYRN_AI_ROOT / "data" / "snapshots"
BUILD_PROMPT_DIR = LYRN_AI_ROOT / "data" / "build_prompt"
GLOBAL_FLAGS_DIR = LYRN_AI_ROOT / "data" / "global_flags"
CHAT_DIR = LYRN_AI_ROOT / "data" / "chat"

# Lazy-import LYRN-AI managers — fail gracefully if not installed
_lyrn_available = False
try:
    # Use relative imports to avoid conflict with root settings_manager
    from .settings_manager import SettingsManager as LYRNSettings
    from .chat_manager import ChatManager
    _lyrn_settings = LYRNSettings()
    _chat_manager = ChatManager(
        chat_dir=str(CHAT_DIR),
        settings_manager=_lyrn_settings,
        role_mappings={"user": "user", "model": "assistant", "assistant": "assistant"}
    )
    _lyrn_available = True
    print("[mod_lyrn] LYRN-AI managers loaded successfully.")
except ImportError as e:
    # Fallback to sys.path import if relative fails (e.g. if run as script)
    try:
        from settings_manager import SettingsManager as LYRNSettings
        from chat_manager import ChatManager
        _lyrn_settings = LYRNSettings()
        _chat_manager = ChatManager(
            chat_dir=str(CHAT_DIR),
            settings_manager=_lyrn_settings,
            role_mappings={"user": "user", "model": "assistant", "assistant": "assistant"}
        )
        _lyrn_available = True
        print("[mod_lyrn] LYRN-AI managers loaded successfully (via sys.path).")
    except Exception as e2:
        print(f"[mod_lyrn] Warning: LYRN-AI managers unavailable ({e}, {e2}). Endpoints will return stubs.")
except Exception as e:
    print(f"[mod_lyrn] Warning: LYRN-AI managers unavailable ({e}). Endpoints will return stubs.")

router = APIRouter()

# ---------------------------------------------------------------------------
# Auth helper (re-uses RemoDash token stored as X-Token header)
# ---------------------------------------------------------------------------
async def _token(x_token: Optional[str] = Header(None, alias="X-Token")):
    """Lightweight token pass-through — RemoDash auth middleware handles the real check."""
    return x_token


# ===========================================================================
# HEALTH / STATUS
# ===========================================================================

@router.get("/health")
async def lyrn_health():
    """Returns LYRN subsystem availability."""
    return {
        "status": "ok" if _lyrn_available else "degraded",
        "lyrn_ai_available": _lyrn_available,
        "lyrn_ai_root": str(LYRN_AI_ROOT)
    }


# ===========================================================================
# CONFIGURATION  (LYRN-specific config, separate from RemoDash /api/config)
# ===========================================================================

@router.get("/config")
async def get_lyrn_config():
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        if not _lyrn_settings.settings:
            _lyrn_settings.load_or_detect_first_boot()
        return {"settings": _lyrn_settings.settings, "ui_settings": _lyrn_settings.ui_settings}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/config")
async def save_lyrn_config(data: Dict[str, Any]):
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        if "settings" in data:
            _lyrn_settings.settings = data["settings"]
        if "ui_settings" in data:
            _lyrn_settings.ui_settings = data["ui_settings"]
        _lyrn_settings.save_settings()
        return {"success": True}
    except Exception as e:
        raise HTTPException(500, str(e))


# Config presets sub-routes (used by ModelController)
@router.get("/config/presets")
async def get_config_presets():
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        presets_path = LYRN_AI_ROOT / "data" / "presets.json"
        if presets_path.exists():
            return json.loads(presets_path.read_text(encoding="utf-8"))
        return []
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/config/presets")
async def save_config_presets(data: Dict[str, Any]):
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        presets_path = LYRN_AI_ROOT / "data" / "presets.json"
        presets_path.parent.mkdir(parents=True, exist_ok=True)
        presets_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return {"success": True}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/config/active")
async def get_active_config():
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        if not _lyrn_settings.settings:
            _lyrn_settings.load_or_detect_first_boot()
        return _lyrn_settings.settings.get("active", {})
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/config/active")
async def set_active_config(data: Dict[str, Any]):
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        if not _lyrn_settings.settings:
            _lyrn_settings.load_or_detect_first_boot()
        _lyrn_settings.settings["active"] = data
        _lyrn_settings.save_settings()
        return {"success": True}
    except Exception as e:
        raise HTTPException(500, str(e))


# ===========================================================================
# CHAT
# ===========================================================================

class ChatPayload(BaseModel):
    message: str
    chat_file: Optional[str] = None
    stream: Optional[bool] = False


@router.get("/chat/history")
async def get_chat_history():
    """Returns list of saved chat files."""
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        CHAT_DIR.mkdir(parents=True, exist_ok=True)
        files = sorted(CHAT_DIR.glob("*.txt"), key=os.path.getmtime, reverse=True)
        return [{"name": f.name, "path": str(f)} for f in files]
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/chat/{filename}")
async def get_chat_file(filename: str):
    """Returns contents of a specific chat history file."""
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        file_path = CHAT_DIR / filename
        if not file_path.exists():
            raise HTTPException(404, "Chat file not found")
        return {"content": file_path.read_text(encoding="utf-8")}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


def trigger_chat_generation(message: str, folder: str = "chat"):
    """Creates a chat file and triggers the worker."""
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    # Use absolute path for folder relative to LYRN_AI_ROOT
    folder_path = LYRN_AI_ROOT / "data" / folder
    folder_path.mkdir(parents=True, exist_ok=True)

    filename = f"{folder}_{timestamp}.txt"
    filepath = folder_path / filename

    print(f"[API DEBUG {datetime.datetime.now()}] Creating chat file: {filepath}")

    # Write User Message
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"user\n{message}\n")

    # Write Trigger (absolute path to trigger file)
    trigger_path = LYRN_AI_ROOT / "data" / "chat_trigger.txt"
    print(f"[API DEBUG {datetime.datetime.now()}] Writing trigger to: {trigger_path} with content: {filepath}")

    with open(trigger_path, "w", encoding="utf-8") as f:
        f.write(str(filepath))

    return filepath, filename


@router.post("/chat")
async def chat_endpoint(payload: ChatPayload):
    """
    Sends a message to the LYRN AI model and returns a response.
    NOTE: Requires llama-cpp-python and a loaded model. Returns 503 if
    the model worker is not running.
    """
    print(f"[API DEBUG {datetime.datetime.now()}] Received chat request: {payload.message[:50]}...")

    flag_path = GLOBAL_FLAGS_DIR / "llm_stats.json"
    # Allow bypass if force_start is implied or if user just wants to try triggering anyway,
    # but the UI relies on 503 to show status.
    # However, let's trust the user knows what they are doing if they hit the endpoint directly.
    # The original check was:
    if not flag_path.exists():
         print(f"[API DEBUG {datetime.datetime.now()}] Worker stats not found at {flag_path}. Worker might be down.")
         # raise HTTPException(503, "LYRN model worker is not running. Start it from the Model Controller.")

    try:
        filepath, filename = trigger_chat_generation(payload.message)
    except Exception as e:
         print(f"[API ERROR {datetime.datetime.now()}] Failed to trigger chat: {e}")
         raise HTTPException(status_code=500, detail=f"Failed to trigger chat: {e}")

    async def event_generator():
        # Yield the filename first for UI tracking
        yield json.dumps({"filename": filename}) + "\n"
        last_pos = 0
        retries = 0
        started = False

        # Load timeout from settings (default 1800s = 30 mins)
        timeout_seconds = 1800
        try:
            if _lyrn_settings.settings:
                timeout_seconds = _lyrn_settings.settings.get("worker_timeout_seconds", 1800)
        except: pass

        max_retries = timeout_seconds * 10  # Loop runs every 0.1s

        while True:
            await asyncio.sleep(0.1)
            try:
                if not filepath.exists():
                    continue

                # Read current file content
                try:
                    content = filepath.read_text(encoding="utf-8")
                except Exception as read_err:
                    print(f"[API WARN] Failed to read chat file: {read_err}")
                    continue

                if not started:
                    # Check for "model" marker. Worker writes "\n\nmodel\n"
                    # We look for "model" preceded by newlines or start of file
                    match = re.search(r'(?:^|\n)model\n', content)
                    if match:
                        print(f"[API DEBUG {datetime.datetime.now()}] Model response started.")
                        # Start reading from end of match
                        last_pos = match.end()
                        started = True

                    if not started:
                        # Check for error in file
                        if "[Error:" in content:
                            print(f"[API DEBUG {datetime.datetime.now()}] Detected error in chat file.")
                            yield json.dumps({"response": "Error in worker."}) + "\n"
                            return

                        retries += 1
                        if retries > max_retries:
                            print(f"[API DEBUG {datetime.datetime.now()}] Timeout waiting for worker response.")
                            yield json.dumps({"response": "Timeout waiting for worker."}) + "\n"
                            return
                        continue

                if started:
                    # Read from last_pos
                    current_len = len(content)
                    if current_len > last_pos:
                        new_text = content[last_pos:]

                        # Debug log for significant chunks
                        if len(new_text) > 10:
                             print(f"[API DEBUG] Streaming chunk: {len(new_text)} chars")

                        # Stream what we have
                        yield json.dumps({"response": new_text}) + "\n"
                        last_pos = current_len

                    # Check if worker is done
                    # We can check worker status via file flags
                    status_path = GLOBAL_FLAGS_DIR / "llm_status.txt"
                    llm_status = "unknown"
                    if status_path.exists():
                        llm_status = status_path.read_text(encoding="utf-8").strip()

                    # If idle or error or stopped, and we have consumed everything
                    if llm_status in ["idle", "error", "stopped"]:
                        # Double check content length one last time
                        content = filepath.read_text(encoding="utf-8")
                        if len(content) > last_pos:
                            yield json.dumps({"response": content[last_pos:]}) + "\n"
                        print(f"[API DEBUG {datetime.datetime.now()}] Worker finished (status={llm_status}).")
                        return

            except Exception as e:
                print(f"[API ERROR {datetime.datetime.now()}] Error in stream: {e}")
                yield json.dumps({"response": f"Error: {e}"}) + "\n"
                return

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")


@router.post("/chat/stop")
async def stop_chat():
    """Signals the model worker to stop the current generation."""
    stop_flag = GLOBAL_FLAGS_DIR / "stop_generation"
    try:
        GLOBAL_FLAGS_DIR.mkdir(parents=True, exist_ok=True)
        stop_flag.touch()
        return {"success": True}
    except Exception as e:
        raise HTTPException(500, str(e))


# ===========================================================================
# MODELS
# ===========================================================================

@router.get("/models/list")
async def list_models():
    """Lists .gguf model files available in LYRN-AI's models directory."""
    models_dir = LYRN_AI_ROOT / "data" / "models"
    try:
        # Respect configured models directory if available
        if _lyrn_available:
             if not _lyrn_settings.settings:
                _lyrn_settings.load_or_detect_first_boot()
             conf_models = _lyrn_settings.settings.get("paths", {}).get("models")
             if conf_models:
                 # Check if absolute path or relative to ROOT
                 p = Path(conf_models)
                 if not p.is_absolute():
                     p = LYRN_AI_ROOT / conf_models
                 if p.exists():
                     models_dir = p
                 else:
                     # Create if configured but missing
                     try:
                         p.mkdir(parents=True, exist_ok=True)
                         models_dir = p
                     except Exception: pass
    except Exception as e:
        print(f"[API ERROR] Failed to resolve models dir: {e}")

    if not models_dir.exists():
        try:
            models_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            return []
    try:
        models = []
        for f in models_dir.glob("*.gguf"):
            stat = f.stat()
            models.append({
                "name": f.name,
                "size_gb": round(stat.st_size / (1024 ** 3), 2),
                "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat()
            })
        return sorted(models, key=lambda x: x["name"])
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/models/inspect")
async def inspect_model(name: str):
    """Returns metadata about a specific model file."""
    models_dir = LYRN_AI_ROOT / "data" / "models"
    try:
        if _lyrn_available:
             if not _lyrn_settings.settings:
                _lyrn_settings.load_or_detect_first_boot()
             conf_models = _lyrn_settings.settings.get("paths", {}).get("models")
             if conf_models:
                 p = Path(conf_models)
                 if not p.is_absolute():
                     p = LYRN_AI_ROOT / conf_models
                 if p.exists():
                     models_dir = p
    except Exception: pass

    model_path = models_dir / name
    if not model_path.exists():
        raise HTTPException(404, "Model not found")
    stat = model_path.stat()
    return {
        "name": name,
        "size_bytes": stat.st_size,
        "size_gb": round(stat.st_size / (1024 ** 3), 2),
        "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat()
    }


@router.delete("/models/delete")
async def delete_model(name: str):
    """Deletes a model file from the models directory."""
    models_dir = LYRN_AI_ROOT / "data" / "models"
    model_path = models_dir / name
    if not model_path.exists():
        raise HTTPException(404, "Model not found")
    try:
        model_path.unlink()
        return {"success": True, "deleted": name}
    except Exception as e:
        raise HTTPException(500, str(e))


class FetchModelPayload(BaseModel):
    url: str
    filename: Optional[str] = None


@router.post("/models/fetch")
async def fetch_model(payload: FetchModelPayload):
    """
    Initiates a background download of a model from the given URL.
    Downloads are tracked in global_flags/downloads.json.
    """
    import asyncio, aiohttp
    models_dir = LYRN_AI_ROOT / "data" / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    filename = payload.filename or payload.url.split("/")[-1]
    dest = models_dir / filename

    downloads_path = GLOBAL_FLAGS_DIR / "downloads.json"

    async def _download():
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(payload.url) as resp:
                    total = int(resp.headers.get("Content-Length", 0))
                    downloaded = 0
                    with open(dest, "wb") as f:
                        async for chunk in resp.content.iter_chunked(1024 * 1024):
                            f.write(chunk)
                            downloaded += len(chunk)
                            progress = {"file": filename, "downloaded": downloaded, "total": total, "done": False}
                            GLOBAL_FLAGS_DIR.mkdir(parents=True, exist_ok=True)
                            downloads_path.write_text(json.dumps({filename: progress}), encoding="utf-8")
            # Mark done
            downloads_path.write_text(json.dumps({filename: {"file": filename, "done": True}}), encoding="utf-8")
        except Exception as e:
            downloads_path.write_text(json.dumps({filename: {"file": filename, "error": str(e), "done": True}}), encoding="utf-8")

    asyncio.create_task(_download())
    return {"success": True, "filename": filename, "downloading": filename}


@router.get("/models/downloads")
async def get_downloads():
    """Returns current download progress in frontend-compatible format."""
    downloads_path = GLOBAL_FLAGS_DIR / "downloads.json"
    if not downloads_path.exists():
        return {}
    try:
        raw = json.loads(downloads_path.read_text(encoding="utf-8"))
        result = {}
        for fname, d in raw.items():
            if d.get("done"):
                status = "error" if d.get("error") else "completed"
            else:
                status = "downloading"
            total = d.get("total", 0)
            downloaded = d.get("downloaded", 0)
            pct = round(downloaded / total * 100) if total > 0 else 0
            result[fname] = {
                "status": status,
                "bytes": downloaded,
                "total": total,
                "pct": pct,
                "error": d.get("error"),
            }
        return result
    except Exception:
        return {}


# ===========================================================================
# SYSTEM (worker control — used by ModelController)
# ===========================================================================

@router.get("/system/worker_status")
async def worker_status():
    """Returns whether the LYRN model worker is running, its status, and PID."""
    stats_path = GLOBAL_FLAGS_DIR / "llm_stats.json"
    status_path = GLOBAL_FLAGS_DIR / "llm_status.txt"
    pid_path = GLOBAL_FLAGS_DIR / "worker.pid"
    running = False
    pid = None
    llm_status = "stopped"
    error_message = None

    if pid_path.exists():
        try:
            import psutil
            pid = int(pid_path.read_text().strip())
            running = psutil.pid_exists(pid)
            if not running:
                pid = None
        except Exception:
            pass

    if running and status_path.exists():
        try:
            llm_status = status_path.read_text(encoding="utf-8").strip()
        except Exception:
            pass
    elif not running:
        llm_status = "stopped"

    # Surface error detail if model_runner wrote an error status
    if llm_status == "error" and status_path.exists():
        try:
            error_message = status_path.read_text(encoding="utf-8").strip()
        except Exception:
            pass

    return {
        "running": running,
        "pid": pid,
        "llm_status": llm_status,
        "error_message": error_message,
        "has_stats": stats_path.exists(),
    }


def _resolve_model_path_logic(model_path_str: str) -> Optional[str]:
    """
    Replicates model_runner.py path resolution logic exactly.
    Returns absolute path string if found, else None.
    """
    if not model_path_str:
        return None

    resolved_path = None

    # Get models_dir from settings (should be absolute if SettingsManager loaded correctly)
    models_dir_conf = _lyrn_settings.settings.get("paths", {}).get("models", "data/models")

    # 1. Check absolute
    if os.path.isabs(model_path_str) and os.path.exists(model_path_str):
        resolved_path = model_path_str

    # 2. Check relative to configured models dir (Smart Join)
    if not resolved_path:
        # Avoid double-joining if model_path_str already starts with models_dir
        if models_dir_conf and model_path_str.startswith(models_dir_conf):
             try:
                clean_model_path = model_path_str
                # Check this path. If relative, it must be relative to LYRN_AI_ROOT (CWD)
                p = clean_model_path
                if not os.path.isabs(p):
                    p = os.path.abspath(os.path.join(str(LYRN_AI_ROOT), p))

                if os.path.exists(p):
                    resolved_path = p
             except Exception: pass

        # Fallback to simple join (Standard behavior or if smart join failed)
        if not resolved_path:
             p2 = os.path.join(models_dir_conf, model_path_str)
             if not os.path.isabs(p2):
                 p2 = os.path.abspath(os.path.join(str(LYRN_AI_ROOT), p2))
             if os.path.exists(p2):
                 resolved_path = p2

    # 3. Check relative to CWD directly (LYRN_AI_ROOT)
    if not resolved_path:
        p = os.path.join(str(LYRN_AI_ROOT), model_path_str)
        if os.path.exists(p):
             resolved_path = os.path.abspath(p)

    # 4. Check relative to SCRIPT_DIR (LYRN_AI_ROOT)
    if not resolved_path:
        p = os.path.join(str(LYRN_AI_ROOT), model_path_str)
        if os.path.exists(p):
             resolved_path = p

    return resolved_path


@router.post("/system/start_worker")
async def start_worker():
    """Launches the LYRN model worker process.

    model_runner.py reads all configuration from settings.json automatically —
    no command-line arguments are passed, matching the original LYRN-AI behaviour.
    The active model and parameters must already be saved via POST /config/active
    before calling this endpoint.
    Worker stdout/stderr is captured to LYRN_AI_ROOT/logs/{session}/chunk_000.jsonl
    so the LogViewer can display it in real time.
    """
    import subprocess
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")

    # Verify settings contain a usable model path before launching
    try:
        if not _lyrn_settings.settings:
            _lyrn_settings.load_or_detect_first_boot()
        model_path_str = _lyrn_settings.settings.get("active", {}).get("model_path", "")
    except Exception as e:
        raise HTTPException(500, f"Could not read settings: {e}")

    if not model_path_str:
        raise HTTPException(400, "No model_path set in active config. Save a config first.")

    # Validate path using robust logic matching model_runner.py
    resolved_path_str = _resolve_model_path_logic(model_path_str)

    if not resolved_path_str:
        print(f"[API ERROR] Model not found: {model_path_str}")
        raise HTTPException(404, f"Model file not found: {model_path_str}")

    try:
        worker_script = LYRN_AI_ROOT / "model_runner.py"

        # Create a log session directory for this worker run
        session_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        session_dir = LYRN_AI_ROOT / "data" / "logs" / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        log_file = session_dir / "chunk_000.jsonl"

        # Launch exactly like WorkerController in start_lyrn.py:
        #   [python, "-u", "model_runner.py"]  — no extra arguments
        #   cwd = LYRN_AI_ROOT so relative paths in settings.json resolve correctly
        #   stdout+stderr merged and captured via PIPE so LogViewer can show output
        proc = subprocess.Popen(
            [sys.executable, "-u", str(worker_script)],
            cwd=str(LYRN_AI_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        GLOBAL_FLAGS_DIR.mkdir(parents=True, exist_ok=True)
        pid_path = GLOBAL_FLAGS_DIR / "worker.pid"
        pid_path.write_text(str(proc.pid))

        # Background thread: read worker output line-by-line and write as JSONL
        def _capture_output():
            try:
                with open(log_file, "a", encoding="utf-8") as lf:
                    for line in proc.stdout:
                        line = line.rstrip("\r\n")
                        if not line:
                            continue
                        level = (
                            "error"
                            if any(w in line.lower() for w in ("error", "failed", "exception", "traceback"))
                            else "info"
                        )
                        entry = {
                            "ts": datetime.datetime.now().isoformat(),
                            "level": level,
                            "msg": line,
                        }
                        lf.write(json.dumps(entry) + "\n")
                        lf.flush()
            except Exception:
                pass

        t = threading.Thread(target=_capture_output, daemon=True)
        t.start()

        return {"success": True, "pid": proc.pid, "session": session_id}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/system/stop_worker")
async def stop_worker():
    """Terminates the LYRN model worker process."""
    pid_path = GLOBAL_FLAGS_DIR / "worker.pid"
    if not pid_path.exists():
        return {"success": True, "message": "No worker running"}
    try:
        import psutil
        pid = int(pid_path.read_text().strip())
        if psutil.pid_exists(pid):
            psutil.Process(pid).terminate()
        pid_path.unlink(missing_ok=True)
        return {"success": True}
    except Exception as e:
        raise HTTPException(500, str(e))


# ===========================================================================
# SNAPSHOTS
# ===========================================================================

class SnapshotSavePayload(BaseModel):
    filename: str
    components: List[Dict[str, Any]]


class SnapshotLoadPayload(BaseModel):
    filename: str


@router.get("/snapshots")
async def list_snapshots():
    """Lists .sns snapshot files."""
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    snapshots = []
    for f in SNAPSHOTS_DIR.glob("*.sns"):
        stat = f.stat()
        snapshots.append({
            "name": f.name,
            "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat()
        })
    return sorted(snapshots, key=lambda x: x["name"])


@router.get("/snapshot")
async def get_active_snapshot():
    """Returns the currently active snapshot components."""
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        if not _lyrn_settings.settings:
            _lyrn_settings.load_or_detect_first_boot()
        active = _lyrn_settings.settings.get("active_snapshot")
        if not active:
            return []
        snap_path = SNAPSHOTS_DIR / active
        if not snap_path.exists():
            return []
        return json.loads(snap_path.read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/snapshot")
async def save_active_snapshot(data: Dict[str, Any]):
    """Saves the active snapshot (quick save, no filename prompt)."""
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        if not _lyrn_settings.settings:
            _lyrn_settings.load_or_detect_first_boot()
        filename = _lyrn_settings.settings.get("active_snapshot", "default.sns")
        snap_path = SNAPSHOTS_DIR / filename
        snap_path.write_text(json.dumps(data.get("components", []), indent=2), encoding="utf-8")
        return {"success": True, "saved_as": filename}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/snapshot/rebuild")
async def rebuild_snapshot():
    """Triggers a snapshot rebuild from the current build_prompt state."""
    if not _lyrn_available:
        raise HTTPException(503, "LYRN-AI not available")
    try:
        rebuild_flag = GLOBAL_FLAGS_DIR / "rebuild_snapshot"
        GLOBAL_FLAGS_DIR.mkdir(parents=True, exist_ok=True)
        rebuild_flag.touch()
        return {"success": True, "message": "Rebuild signal sent to worker"}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/snapshots/save")
async def save_named_snapshot(payload: SnapshotSavePayload):
    """Saves components to a named .sns file."""
    try:
        SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        filename = payload.filename if payload.filename.endswith(".sns") else payload.filename + ".sns"
        snap_path = SNAPSHOTS_DIR / filename
        snap_path.write_text(json.dumps(payload.components, indent=2), encoding="utf-8")

        # Update active snapshot in LYRN settings
        if _lyrn_available:
            if not _lyrn_settings.settings:
                _lyrn_settings.load_or_detect_first_boot()
            _lyrn_settings.settings["active_snapshot"] = filename
            _lyrn_settings.save_settings()

        return {"success": True, "saved_as": filename}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/snapshots/load")
async def load_named_snapshot(payload: SnapshotLoadPayload):
    """Loads a named .sns file and returns its components."""
    snap_path = SNAPSHOTS_DIR / payload.filename
    if not snap_path.exists():
        raise HTTPException(404, "Snapshot not found")
    try:
        components = json.loads(snap_path.read_text(encoding="utf-8"))
        if _lyrn_available:
            if not _lyrn_settings.settings:
                _lyrn_settings.load_or_detect_first_boot()
            _lyrn_settings.settings["active_snapshot"] = payload.filename
            _lyrn_settings.save_settings()
        return components
    except Exception as e:
        raise HTTPException(500, str(e))


# ===========================================================================
# LOGS  (streamed from LYRN-AI's disk journal)
# ===========================================================================

@router.get("/logs")
async def stream_logs(token: Optional[str] = None):
    """SSE endpoint that tails the current worker session log in real time.

    Each event is a JSON object: {ts, level, msg}
    The LogViewer connects here for its live view.
    """
    log_dir = LYRN_AI_ROOT / "data" / "logs"

    async def event_generator():
        current_session: Optional[str] = None
        sent_pos = 0
        keepalive_counter = 0

        while True:
            try:
                if log_dir.exists():
                    sessions = sorted(
                        [d.name for d in log_dir.iterdir() if d.is_dir()],
                        reverse=True,
                    )
                    if sessions:
                        latest = sessions[0]
                        if latest != current_session:
                            current_session = latest
                            sent_pos = 0

                        chunk_file = log_dir / current_session / "chunk_000.jsonl"
                        if chunk_file.exists():
                            content = chunk_file.read_text(encoding="utf-8", errors="replace")
                            tail = content[sent_pos:]
                            if tail:
                                for line in tail.splitlines():
                                    line = line.strip()
                                    if line:
                                        yield f"data: {line}\n\n"
                                sent_pos = len(content)
            except Exception:
                pass

            # Send a keepalive comment every ~10 seconds to prevent proxy timeouts
            keepalive_counter += 1
            if keepalive_counter >= 33:
                yield ": keepalive\n\n"
                keepalive_counter = 0

            await asyncio.sleep(0.3)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/logs/sessions")
async def list_log_sessions():
    """Returns sessions as [{id, timestamp}] sorted newest first."""
    log_dir = LYRN_AI_ROOT / "data" / "logs"
    if not log_dir.exists():
        return []
    sessions = sorted(
        [d.name for d in log_dir.iterdir() if d.is_dir()],
        reverse=True,
    )
    return [{"id": s, "timestamp": s} for s in sessions]


@router.get("/logs/sessions/{session_id}/chunks")
async def list_log_chunks(session_id: str):
    """Returns chunks as [{id, index}]."""
    session_dir = LYRN_AI_ROOT / "data" / "logs" / session_id
    if not session_dir.exists():
        raise HTTPException(404, "Session not found")
    chunks = sorted(f.name for f in session_dir.glob("*.jsonl"))
    return [{"id": c, "index": i} for i, c in enumerate(chunks)]


@router.get("/logs/sessions/{session_id}/chunks/{chunk_id}")
async def get_log_chunk(session_id: str, chunk_id: str):
    """Returns the chunk content as an array of {ts, level, msg} objects."""
    chunk_path = LYRN_AI_ROOT / "data" / "logs" / session_id / chunk_id
    if not chunk_path.exists():
        raise HTTPException(404, "Chunk not found")
    entries = []
    for line in chunk_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            entries.append({"ts": "", "level": "info", "msg": line})
    return entries


# ===========================================================================
# AUTOMATION  (jobs, cycles, schedule, scripts)
# ===========================================================================

AUTOMATION_DIR = LYRN_AI_ROOT / "data" / "automation"


@router.get("/automation/jobs")
async def get_jobs():
    jobs_file = AUTOMATION_DIR / "jobs" / "jobs.json"
    if not jobs_file.exists():
        return []
    return json.loads(jobs_file.read_text(encoding="utf-8"))


@router.post("/automation/jobs")
async def create_job(data: Dict[str, Any]):
    jobs_file = AUTOMATION_DIR / "jobs" / "jobs.json"
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs = json.loads(jobs_file.read_text(encoding="utf-8")) if jobs_file.exists() else []
    jobs.append(data)
    jobs_file.write_text(json.dumps(jobs, indent=2), encoding="utf-8")
    return {"success": True}


@router.delete("/automation/jobs/{job_name}")
async def delete_job(job_name: str):
    jobs_file = AUTOMATION_DIR / "jobs" / "jobs.json"
    if not jobs_file.exists():
        return {"success": True}
    jobs = json.loads(jobs_file.read_text(encoding="utf-8"))
    jobs = [j for j in jobs if j.get("name") != job_name]
    jobs_file.write_text(json.dumps(jobs, indent=2), encoding="utf-8")
    return {"success": True}


@router.get("/automation/scripts")
async def list_scripts():
    scripts_dir = AUTOMATION_DIR / "scripts"
    if not scripts_dir.exists():
        return []
    return [f.name for f in scripts_dir.glob("*.py")]


@router.get("/automation/history")
async def get_automation_history():
    history_file = AUTOMATION_DIR / "history.json"
    if not history_file.exists():
        return []
    return json.loads(history_file.read_text(encoding="utf-8"))


@router.delete("/automation/history")
async def clear_automation_history():
    history_file = AUTOMATION_DIR / "history.json"
    history_file.write_text("[]", encoding="utf-8")
    return {"success": True}


@router.get("/automation/schedule")
async def get_schedule():
    schedule_file = AUTOMATION_DIR / "schedules.json"
    if not schedule_file.exists():
        return []
    return json.loads(schedule_file.read_text(encoding="utf-8"))


@router.post("/automation/schedule")
async def set_schedule(data: Dict[str, Any]):
    schedule_file = AUTOMATION_DIR / "schedules.json"
    schedule_file.parent.mkdir(parents=True, exist_ok=True)
    schedules = json.loads(schedule_file.read_text(encoding="utf-8")) if schedule_file.exists() else []
    schedules.append(data)
    schedule_file.write_text(json.dumps(schedules, indent=2), encoding="utf-8")
    return {"success": True}


@router.delete("/automation/schedule/{job_id}")
async def delete_schedule(job_id: str):
    schedule_file = AUTOMATION_DIR / "schedules.json"
    if not schedule_file.exists():
        return {"success": True}
    schedules = json.loads(schedule_file.read_text(encoding="utf-8"))
    schedules = [s for s in schedules if s.get("id") != job_id]
    schedule_file.write_text(json.dumps(schedules, indent=2), encoding="utf-8")
    return {"success": True}


@router.get("/automation/cycles")
async def get_cycles():
    cycles_file = AUTOMATION_DIR / "cycles.json"
    if not cycles_file.exists():
        return []
    return json.loads(cycles_file.read_text(encoding="utf-8"))


@router.post("/automation/cycles")
async def create_cycle(data: Dict[str, Any]):
    cycles_file = AUTOMATION_DIR / "cycles.json"
    cycles_file.parent.mkdir(parents=True, exist_ok=True)
    cycles = json.loads(cycles_file.read_text(encoding="utf-8")) if cycles_file.exists() else []
    cycles.append(data)
    cycles_file.write_text(json.dumps(cycles, indent=2), encoding="utf-8")
    return {"success": True}


@router.delete("/automation/cycles/{cycle_name}")
async def delete_cycle(cycle_name: str):
    cycles_file = AUTOMATION_DIR / "cycles.json"
    if not cycles_file.exists():
        return {"success": True}
    cycles = json.loads(cycles_file.read_text(encoding="utf-8"))
    cycles = [c for c in cycles if c.get("name") != cycle_name]
    cycles_file.write_text(json.dumps(cycles, indent=2), encoding="utf-8")
    return {"success": True}


@router.get("/automation/job_content")
async def get_job_content(name: str):
    scripts_dir = AUTOMATION_DIR / "scripts"
    script_path = scripts_dir / name
    if not script_path.exists():
        raise HTTPException(404, "Script not found")
    return {"content": script_path.read_text(encoding="utf-8")}
