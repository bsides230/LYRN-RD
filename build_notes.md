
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
- Removed LYRN-only token storage dependency in LYRN module apps by adding fallback reads to a shared token key (`remodash_admin_token`) while preserving backward compatibility with `lyrn_admin_token`.
- Updated dashboard token persistence to write both keys and to read shared key first on boot. This removes the practical split between legacy standalone LYRN auth storage and module auth flow.
- No backend auth model changes were made; this update is focused on token propagation/consumption consistency for module-installed apps.

### Logging
- No logging channels were removed.
- Existing frontend error paths and status logs remain unchanged; only token-source lookup/persistence behavior was updated.
