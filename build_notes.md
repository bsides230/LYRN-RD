## Updates - [Date]

### Module Improvements
- **Graceful Shutdown:** Implemented a `shutdown_event` in `mod_xtts` and `mod_kokoro` to handle server shutdown signals gracefully.
  - Ensures TTS generation tasks are aborted immediately upon server stop.
  - Prevents the server from hanging indefinitely while waiting for background threads to finish.
  - Patched `mod_kokoro` model loading to exit early if shutdown is requested during initialization.

## Updates - [2026-02-26]

### mod_lyrn path alignment (new module layout)
- Updated default chat storage paths from legacy `chat` / `chat_parsed` to module-scoped paths under `mod_lyrn/data/`.
- Updated startup/chat API fallback resolution to use `mod_lyrn/data/chat`, so chat history endpoints (including delete/clear) target the same folder expected by the module system.
- Updated chat trigger file creation to write directly into the configured chat directory path from settings, instead of assuming a hardcoded top-level `chat/` folder.
- Updated model runner fallback chat path to `mod_lyrn/data/chat` for consistency with API and startup path resolution.

### Logging
- Retained and relied on existing server-side logs/prints in chat trigger and chat deletion flows so path resolution remains observable in `server_output.log` during button-path verification.
- No new logging dependencies were added; this update keeps runtime behavior simple and traceable with current logging output.
