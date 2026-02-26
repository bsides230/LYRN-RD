
## Updates - [Date]

### Module Improvements
- **Graceful Shutdown:** Implemented a `shutdown_event` in `mod_xtts` and `mod_kokoro` to handle server shutdown signals gracefully.
  - Ensures TTS generation tasks are aborted immediately upon server stop.
  - Prevents the server from hanging indefinitely while waiting for background threads to finish.
  - Patched `mod_kokoro` model loading to exit early if shutdown is requested during initialization.

## Updates - 2026-02-26

### LYRN module packaging/path alignment
- Reviewed `deprecated/LYRN-AI` and aligned `modules/mod_lyrn` runtime path behavior so all runtime writes/reads resolve inside the module root (`modules/mod_lyrn/data/...`) instead of process CWD.
- Added the full `build_prompt` tree into `modules/mod_lyrn/data/build_prompt` so snapshot builder and master prompt assembly run from packaged module assets.
- Updated LYRN automation and delta managers to use module-root defaults and relative-import fallbacks, preserving existing behavior while making .mdpk extraction location-safe.
- Updated scheduler components under `modules/mod_lyrn/data/automation` to resolve imports and file paths from the module-local automation folder.
- Added a module-local Server Status app asset and updated LYRN overlay dock path so overlay items no longer depend on global `/modules/ServerStatus.html`.

### Logging
- Preserved and clarified existing logging surfaces (`[mod_lyrn]`, `[Runner]`, `[API DEBUG]`) while changing only path resolution mechanics.
- Added clearer scheduler watcher import failure log context to print the module root path when import bootstrap fails.
- No logging channels were removed; path-related diagnostics remain intact for troubleshooting module installs.

## Updates - 2026-02-26 (Auth follow-up)

### LYRN auth unification for module mode
- Removed LYRN-only token storage dependency in LYRN module apps by adding fallback reads to a shared token key (`remodash_admin_token`) while preserving backward compatibility with `admin_token`.
- Updated dashboard token persistence to write both keys and to read shared key first on boot. This removes the practical split between legacy standalone LYRN auth storage and module auth flow.
- No backend auth model changes were made; this update is focused on token propagation/consumption consistency for module-installed apps.

### Logging
- No logging channels were removed.
- Existing frontend error paths and status logs remain unchanged; only token-source lookup/persistence behavior was updated.

## Updates - 2026-02-26 (Model path + auth simplification)

### Model pathing hardening
- Normalized model directory handling to module-local `modules/mod_lyrn/data/models` and ensured it is auto-created when settings load.
- Updated LYRN API model-directory resolution to a single helper that resolves configured path safely and always creates the directory if missing.
- Simplified model path resolution in worker/API path checks to prioritize module-root-aware paths and avoid CWD-dependent misses.

### Auth behavior alignment
- Removed LYRN module-specific alternate token key usage and aligned LYRN apps back to the same token pattern used by other modules (`admin_token`) under dashboard global auth.
- Removed extra dashboard writes/reads for alternate token key so auth flow stays single-path and predictable.

### Logging
- Kept existing logging behavior and messages intact while adding path resolution consistency.
- Added no new verbose logging noise; existing error output remains focused on missing/invalid model paths.

## Updates - 2026-02-26 (Admin token key alignment)

### Auth key alignment
- Updated LYRN module apps to read `admin_token` first (with no legacy fallback) so module auth lookup matches the global `admin_token.txt` flow.
- Updated dashboard token persistence to store validated tokens under `admin_token` and read `admin_token` first during startup token reuse.
- Removed legacy fallback reads from active code paths to prevent key drift.

### Logging
- No backend logging channels changed.
- Frontend auth error messaging remains unchanged and still references `admin_token.txt` for user troubleshooting.

## Updates - 2026-02-26 (Hard reset: token + model path)

### Model path correction
- Enforced a single model directory source for LYRN module runtime: `modules/mod_lyrn/data/models`.
- Removed configured-models-dir overrides from API resolution and made `_get_models_dir()` always return/create module-root `data/models`.
- Updated API and runner model-path resolution to normalize inputs like `models/<file>.gguf` and `data/models/<file>.gguf` to the fixed module-local models directory.
- Added filename fallback resolution so malformed prefixed entries still resolve to the model file in module-local `data/models`.

### Auth key cleanup
- Removed all legacy LYRN-specific token-key usage from the codebase.
- Set LYRN module apps to use only `admin_token`, defaulting to `NO_AUTH` to support global auth bypass mode.
- Kept dashboard auth storage/read on `admin_token` only.

### Logging
- Preserved existing logging channels and API error output.
- Updated model-path logs to explicitly state fixed module models directory search context when not found.

## Updates - 2026-02-26 (mod_lyrn path audit: chat routes)

### Module path fixes
- Audited the `mod_lyrn` module app button/link route usage, then corrected stale chat frontend API paths in `Chat Interface.html` that still used legacy `/api/...` suffixes after the module base path (`/api/modules/mod_lyrn`).
- Updated chat settings/history/stop/delete calls to use module-router-native endpoints (`/config`, `/chat/stop`, `/chat/{filename}`) so button actions map directly to routes defined by `modules/mod_lyrn/api.py`.
- Added missing backend delete endpoints to match existing chat UI actions:
  - `DELETE /api/modules/mod_lyrn/chat/{filename}` for deleting one chat file.
  - `DELETE /api/modules/mod_lyrn/chat` for clearing all chat files under `mod_lyrn/data/chat`.
- This aligns chat deletion behavior with the module-local chat directory (`modules/mod_lyrn/data/chat`) and removes broken-path 404 behavior from delete/clear chat controls.

### Logging
- Preserved existing logging style and channels in `mod_lyrn` (`[mod_lyrn]`, `[API DEBUG]`, etc.).
- Added no noisy new log streams; path fixes are endpoint-level and retain existing error propagation through HTTP responses.
