# RemoDash Module Standardization Guide

This document defines the **official standard** for building RemoDash modules
(`.mdpk` packages), including single-app modules, multi-app stacks with an
overlay dock, and their API contracts.

---

## 1. What is a `.mdpk`?

A `.mdpk` file is a **ZIP archive** containing a self-contained module
directory. When installed via the Module Manager (Wizard), the contents are
extracted to `modules/{module_id}/`. The server auto-discovers the module on
next start and:

1. Mounts `modules/{id}/web/` as static files at `/modules/{id}/`
2. Imports `modules/{id}/api.py` and registers its `router` at `/api/modules/{id}/`

---

## 2. Single-App Module Structure

```
my_module.mdpk  (ZIP)
├── module.json          ← required: module metadata
├── api.py               ← optional: FastAPI APIRouter
├── requirements.txt     ← optional: pip dependencies
└── web/
    └── index.html       ← main UI, served at /modules/my_module/index.html
```

### `module.json` (required)

```json
{
    "id":          "my_module",
    "name":        "My Module",
    "description": "What this module does.",
    "version":     "1.0.0",
    "author":      "your-name",
    "icon":        "extension",
    "enabled":     true
}
```

Icon values are **Material Symbols** names (e.g. `"folder"`, `"terminal"`,
`"smart_toy"`, `"chat"`).

### `api.py` (optional)

```python
from fastapi import APIRouter

router = APIRouter()

@router.get("/hello")
async def hello():
    return {"message": "Hello from my_module!"}
```

The router is mounted at `/api/modules/my_module/`, so `/hello` becomes
`/api/modules/my_module/hello`.

### `web/index.html` API pattern

Always use **relative paths** that map through the module prefix:

```javascript
// CORRECT — calls /api/modules/my_module/hello
const res = await fetch('/api/modules/my_module/hello');

// WRONG — hardcodes host, breaks on non-localhost deployments
const res = await fetch('http://localhost:8000/api/hello');
```

Define a single constant for the API base:

```javascript
const API = '/api/modules/my_module';

// Usage
const res = await fetch(`${API}/data`);
await fetch(`${API}/save`, { method: 'POST', body: JSON.stringify(data) });
```

---

## 3. Multi-App Stack with Overlay Dock

For modules that are themselves a **suite of sub-apps** (like LYRN AI), the
overlay dock lets users browse sub-apps directly from the floating dock without
opening a main window first.

### Additional fields in `module.json`

```json
{
    "id":      "mod_mystack",
    "name":    "My Stack",
    "icon":    "apps",
    "overlay": "dock.json",
    "enabled": true
}
```

`"overlay"` is a filename relative to `web/` that points to the dock registry.

### `web/dock.json`

Defines the sub-apps that appear in the overlay dock:

```json
{
    "module": "My Stack",
    "apps": [
        {
            "id":   "mystack_app1",
            "name": "App One",
            "icon": "chat",
            "file": "/modules/mod_mystack/apps/AppOne.html"
        },
        {
            "id":   "mystack_app2",
            "name": "App Two",
            "icon": "analytics",
            "file": "/modules/mod_mystack/apps/AppTwo.html"
        }
    ]
}
```

**`file` paths must be absolute** (starting with `/`) so the dashboard can
load them as iframes regardless of where the dashboard itself is hosted.

### Module directory layout

```
mod_mystack.mdpk  (ZIP)
├── module.json          ← includes "overlay": "dock.json"
├── api.py               ← shared backend for all sub-apps
├── requirements.txt
└── web/
    ├── index.html       ← landing page (opened when icon clicked normally)
    ├── dock.json        ← overlay sub-app registry
    ├── lyrn_icon.png    ← 128×128 module icon (placeholder ok)
    └── apps/
        ├── AppOne.html
        └── AppTwo.html
```

### Sub-app API pattern

All sub-apps share the **same API prefix** as the parent module:

```javascript
// In AppOne.html, AppTwo.html — NOT hardcoded localhost
const API = '/api/modules/mod_mystack';

const res = await fetch(`${API}/data`);
```

If porting an existing app that used a standalone server (e.g. LYRN AI's
`http://localhost:8000`), replace the URL root constant:

```javascript
// BEFORE (standalone app)
let coreUrl = localStorage.getItem('lyrn_core_url') || 'http://localhost:8000';

// AFTER (RemoDash module)
let coreUrl = '/api/modules/mod_mystack';
```

Then strip the redundant `/api/` infix from fetch calls:

```javascript
// BEFORE — produces /api/modules/mod_mystack/api/data (WRONG)
fetch(coreUrl + '/api/data')

// AFTER — produces /api/modules/mod_mystack/data (CORRECT)
fetch(coreUrl + '/data')
```

**Exception:** RemoDash-provided endpoints (`/api/config`, `/api/auth/*`,
`/api/files/*`, etc.) should remain as absolute paths — do **not** prefix them
with the module API base.

---

## 4. API Bridge Pattern (porting existing backends)

When integrating an existing Python backend (like LYRN-AI's `start_lyrn.py`
which is a full `FastAPI` app), convert it to an `APIRouter` bridge:

```python
# modules/mod_mystack/api.py

import sys
from pathlib import Path

# Point to the existing backend source without modifying it
BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent / "MyBackend"
sys.path.insert(0, str(BACKEND_ROOT))

from fastapi import APIRouter, HTTPException
from mybackend.manager import DataManager   # import as-is

router = APIRouter()
_manager = DataManager(data_dir=str(BACKEND_ROOT / "data"))  # use absolute path

@router.get("/data")
async def get_data():
    return _manager.fetch_all()
```

**Key rules:**
- Use `Path(__file__).resolve().parent...` to derive absolute paths — never
  use `Path("relative/path")` which resolves relative to the server's cwd.
- Never call `os.chdir()` — it changes the cwd for the whole server.
- Initialize managers once at module load (module-level variables), not per
  request.
- If the original backend has `app = FastAPI(...)`, keep it untouched. The
  bridge re-exposes only the endpoint logic, not the app object.

---

## 5. How the Overlay Dock Works

### Dashboard side (`web/dashboard.html`)

1. `fetchModules()` calls `/api/modules` → receives registry entries including
   `overlay` field if set.
2. The module map entry gets: `overlay: '/modules/{id}/dock.json'`
3. When the user clicks the module icon in the dock, `handleDockClick(mod)`:
   - detects `mod.overlay` is set
   - calls `enterOverlayMode(mod)` instead of `createWindow(mod)`
4. `enterOverlayMode(mod)`:
   - fetches `mod.overlay` (the `dock.json` URL)
   - replaces dock content with buttons for each sub-app
   - changes the handle to a red "close" pill
   - adds `.lyrn-overlay-mode` CSS class to `#floating-dock`
5. Clicking any sub-app button calls `createWindow({id, name, icon, file})`
   which opens an iframe window for that app — overlay stays open.
6. Clicking the red close pill calls `exitOverlayMode()` which restores the
   normal dock via `renderDock()`.

### Handle click in overlay mode

`initDockDrag()` → `stopDrag()` checks `isInOverlayMode`:
```javascript
} else {
    // It was a click, not a drag
    if (isInOverlayMode) {
        exitOverlayMode();
    } else {
        dock.classList.toggle('dock-collapsed');
    }
}
```

---

## 6. module_manager.py Integration

`ModuleManager.discover_modules()` reads `module.json` and preserves the
`overlay` field in the registry:

```python
if meta.get("overlay"):
    entry["overlay"] = meta["overlay"]
```

`/api/modules` (in `server.py`) returns the full registry including `overlay`.

`fetchModules()` in the dashboard constructs the full URL:

```javascript
overlay: m.overlay ? `/modules/${m.id}/${m.overlay}` : null
```

This means the `dock.json` must live in the module's `web/` directory so it
is served by the static file mount.

---

## 7. Packaging a `.mdpk`

```python
import zipfile
from pathlib import Path

module_dir = Path("modules/mod_mystack")
with zipfile.ZipFile("mod_mystack.mdpk", "w", zipfile.ZIP_DEFLATED) as zf:
    for fpath in sorted(module_dir.rglob("*")):
        if fpath.is_file():
            zf.write(fpath, fpath.relative_to(module_dir))
```

The archive root maps directly to `modules/{id}/` on extraction. Do **not**
include the `mod_mystack/` directory itself as the archive root.

---

## 8. Checklist: New Multi-App Module

- [ ] `module.json` with correct `id`, `icon`, `overlay` fields
- [ ] `web/dock.json` with absolute `/modules/{id}/apps/...` file paths
- [ ] `web/index.html` landing page (health check + quick links)
- [ ] `web/apps/*.html` sub-apps using `const API = '/api/modules/{id}'`
- [ ] `api.py` with `router = APIRouter()` implementing all sub-app endpoints
- [ ] No `os.chdir()`, no hardcoded `localhost`, no relative `Path("data")`
- [ ] `requirements.txt` listing any extra pip packages
- [ ] Packaged as `{name}.mdpk` (ZIP, module root = archive root)
- [ ] Module tested by installing via Wizard → sub-apps open and call API
- [ ] Overlay dock tested: icon → overlay open → sub-app opens → close works

---

## Reference: LYRN AI Module (`mod_lyrn`)

The LYRN AI module is the **reference implementation** of the multi-app stack
pattern. Study `modules/mod_lyrn/` to understand:

| File | Purpose |
|---|---|
| `module.json` | Declares `"overlay": "dock.json"` to enable overlay mode |
| `api.py` | Bridges LYRN-AI's Python managers into the RemoDash module API |
| `web/dock.json` | Six LYRN sub-apps with absolute `/modules/mod_lyrn/apps/` paths |
| `web/index.html` | Landing page with health check against `/api/modules/mod_lyrn/health` |
| `web/apps/*.html` | LYRN_v5 UIs with `coreUrl = '/api/modules/mod_lyrn'` |
| `lyrn_ai.mdpk` | Distributable package (root-level, install via Wizard) |
