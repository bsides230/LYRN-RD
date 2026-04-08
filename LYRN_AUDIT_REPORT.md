# LYRN-RD Audit and Cleanup Report

## 1. Executive Summary
- **Current state**: LYRN-RD is functionally a modular dashboard, but it has LYRN-AI deeply embedded inside it as a module (`mod_lyrn`). Additionally, the `web/dashboard.html` file contains CSS and logic specifically targeting LYRN-AI (such as `lyrn-window`, `lyrn-overlay-mode`).
- **Embedded LYRN-AI logic**: LYRN-AI is almost entirely contained within `modules/mod_lyrn`. This includes backend API routes (`modules/mod_lyrn/api.py`), worker management (`model_runner.py`), chat and state logic, and its own UI.
- **Structural cleanliness**: The backend (`server.py`, `core/api/`, `module_manager.py`) is surprisingly clean and modular. The AI logic relies almost entirely on the dynamic module loading system in `module_manager.py`, meaning it is loosely coupled on the Python side. The frontend (`web/dashboard.html`), however, is more tightly coupled, referencing "lyrn" repeatedly in its CSS classes and window management logic.
- **Recommendation**: The backend extraction is as simple as removing the `modules/mod_lyrn` directory or disabling the module. The frontend extraction requires renaming `lyrn-*` CSS classes and JavaScript logic to generic RemoDash names (`rd-*` or `dash-*`), ensuring that the overlay dock and window systems remain generic and functional for other modules.

## 2. Current Architecture Overview
- **Main server entrypoints**: `server.py` is the main FastAPI entrypoint. It loads configurations, handles CORS, and mounts the core APIs.
- **Main frontend entrypoints**: `web/dashboard.html` is the primary SPA for RemoDash. It manages windows, the dock, settings, and communication with the backend.
- **Module/theme system**: Handled by `module_manager.py` and `theme_manager.py`. Modules are discovered in the `modules/` directory. If a module has an `api.py` with a FastAPI router, it's mounted. Static files in `web/` are also mounted.
- **Monolithic bottlenecks**: `server.py` is quite clean. `web/dashboard.html` is a large monolithic file (2600+ lines) containing HTML, CSS, and JS. This is the main bottleneck for frontend modularity.

## 3. LYRN-AI / AI-Specific Integration Inventory
Find and list ALL AI-related integrations:

### Backend Integrations
- **File:** `modules/mod_lyrn/api.py`
  - **Section:** Entire file.
  - **What it does:** Provides the FastAPI routes for LYRN AI features, including `/chat`, `/models`, `/snapshots`, and `/automation`. It loads LYRN specific managers (`ChatManager`, `SettingsManager`).
  - **Depends on:** `fastapi`, `llama-cpp-python` (indirectly via model_runner), core `ModuleManager`.
  - **Core/AI-Specific:** AI-specific.
  - **Risk if removed:** Low. It will simply un-mount these endpoints.

- **File:** `modules/mod_lyrn/model_runner.py`
  - **Section:** Entire file.
  - **What it does:** The background loop that runs the LLM inference (using `llama-cpp-python`), reads prompts, writes to the chat stream file.
  - **Depends on:** `llama-cpp-python`, `psutil`.
  - **Core/AI-Specific:** AI-specific.
  - **Risk if removed:** Low. Backend AI functionality will stop working.

- **File:** `modules/mod_lyrn/chat_manager.py`, `delta_manager.py`, `automation_controller.py`
  - **Section:** Entire files.
  - **What they do:** State management, job scheduling, and conversational history for LYRN AI.
  - **Depends on:** Local file system.
  - **Core/AI-Specific:** AI-specific.
  - **Risk if removed:** Low.

### Frontend Integrations
- **File:** `web/dashboard.html`
  - **Section:** CSS styling block (`<style>`).
  - **What it does:** Contains hardcoded classes like `.lyrn-window`, `.lyrn-overlay-mode`.
  - **Depends on:** Core dashboard UI.
  - **Core/AI-Specific:** Core UI but incorrectly themed/named for AI.
  - **Risk if removed:** High. Removing them breaks the windowing system and the overlay dock. They must be *renamed*.

- **File:** `web/dashboard.html`
  - **Section:** JavaScript block (`<script>`).
  - **What it does:** Hardcodes `localStorage` keys such as `lyrn-settings`, `lyrn_core_url`, `lyrn-conn-hidden`, `lyrn-welcome-hidden`. It also manages `lyrn-window` instantiation in functions like `createWindow`.
  - **Depends on:** Core dashboard logic.
  - **Core/AI-Specific:** Core logic incorrectly branded.
  - **Risk if removed:** High. It breaks settings persistence and window generation. Requires renaming and a small migration script.

- **File:** `web/modules/Terminal.html`, `web/modules/FileExplorer.html`, `web/modules/ImageViewer.html`, etc.
  - **Section:** JavaScript `localStorage` accesses.
  - **What it does:** Fetches `lyrn_core_url` and stores `lyrn_favs`, `lyrn_clipboard`.
  - **Depends on:** Core apps.
  - **Core/AI-Specific:** Core features incorrectly branded.
  - **Risk if removed:** High. Breaks standard module functionality. Needs renaming.

## 4. Dependency Map
- **Backend Coupling:** `server.py` relies on `module_manager.py`. `module_manager.py` dynamically scans the `modules/` folder. It discovers `mod_lyrn/api.py` and mounts it to the router. There are no hardcoded imports from core into `mod_lyrn`.
- **Frontend Coupling:** The frontend creates an iframe-based windowing environment relying on CSS classes like `.lyrn-window`. The backend apps (both core like `FileExplorer.html` and AI like `index.html` inside `mod_lyrn`) rely on the `lyrn_core_url` variable in `localStorage` to talk to `server.py`.

## 5. Removal / Isolation Strategy
- **Backend (`mod_lyrn`)**: Can be completely removed or moved to an external package (`lyrn_ai.mdpk`). It relies on the generic module loader, so removing it will not break the RemoDash core backend.
- **Frontend (`dashboard.html` and `web/modules/*`)**: Must be structurally refactored. We cannot simply delete the `lyrn-` references; we must *rename* them to generic concepts (e.g. `rd-window`, `rd_core_url`). We must also implement a small, temporary Javascript function that copies old `lyrn-*` keys in `localStorage` to the new `rd-*` keys on the first load so users don't lose their settings, favorites, and connection configs.

## 6. Safe Extraction Plan
- **Phase 1: Frontend Renaming (Structural)**
  - Scope: Refactor all `lyrn-*` references in `web/dashboard.html` and core modules (`web/modules/*.html`, `web/sw.js`) to generic terms (`rd-*` or `dash-*`).
  - Files: `web/dashboard.html`, `web/modules/FileExplorer.html`, `web/modules/Terminal.html`, etc.
  - Risks: Breaking the windowing system, dock, or core modules. Losing user settings.
  - Mitigation: Add a Javascript migration block in `dashboard.html` to copy `lyrn-` `localStorage` keys to `rd-` keys before loading settings. Test dragging, resizing, and dock interaction after renaming.

- **Phase 2: Module Extraction (Behavioral)**
  - Scope: Move `modules/mod_lyrn` out of the RemoDash repository into its own standalone package. Remove the `modules/mod_lyrn` directory.
  - Files: `modules/mod_lyrn/`.
  - Risks: None to RemoDash core. LYRN-AI will become an optional add-on that users must install manually.

## 7. Keep vs Remove Classification
| Component | File(s) | Purpose | Classification | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `mod_lyrn` | `modules/mod_lyrn/*` | AI backend, chat, models, automation | **Move to external package** | Already well-isolated as a module. |
| `dashboard.html` CSS | `web/dashboard.html` | Window and dock styling | **Keep, but Rename** | Rename `.lyrn-window` to `.rd-window` etc. |
| `dashboard.html` JS | `web/dashboard.html` | UI logic and settings | **Keep, but Rename** | Rename `lyrn_core_url` etc. Add migration logic. |
| Core Apps JS | `web/modules/*.html` | Core apps logic | **Keep, but Rename** | Rename `lyrn_core_url`, `lyrn_favs` etc. |
| `module_manager.py` | `module_manager.py` | Loads modules | **Keep in LYRN-RD** | Core infrastructure. |

## 8. Files to Review First for Cleanup
The following files should be prioritized for review and cleanup as they contain the tightest coupling to the "lyrn" branding and logic:

1. `web/dashboard.html` (Highest priority. Contains all the CSS classes and core JS logic).
2. `web/modules/FileExplorer.html` (References `lyrn_core_url`, `lyrn_favs`, `lyrn_clipboard`).
3. `web/modules/Terminal.html` (References `lyrn_core_url`).
4. `web/modules/FileEditor.html` (References `lyrn_core_url`, `lyrn-editor-settings`).
5. `web/modules/ImageViewer.html`, `web/modules/MediaViewer.html`, `web/modules/ServerStatus.html` (Reference `lyrn_core_url`).
6. `web/sw.js` (References `lyrn-v5-cache-v1`).
7. `modules/mod_lyrn/` (This entire directory can simply be removed to completely uninstall the AI behavior).

## 9. Final Recommendation
The cleanest path forward is to complete the frontend refactoring (Phase 1) to remove all branding and naming ties to LYRN-AI. This primarily involves renaming CSS classes and `localStorage` keys in `web/dashboard.html` and the core apps in `web/modules/`. Once the frontend is generically named (RemoDash/RD), `modules/mod_lyrn` can be safely deleted from the repository (Phase 2), as it relies purely on the generic module loading system. This will restore LYRN-RD as a completely agnostic, standalone dashboard platform.
