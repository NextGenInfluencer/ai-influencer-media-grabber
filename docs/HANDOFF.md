# Hand-off: Media Grabber 1.0

Read this file first, then `docs/v5-architecture.md` (module contract; the name comes from the old numbering).

## What this app is
A free Windows app for downloading from social sites, editing files, and making captions with translation. In order of importance: the downloaders (posts, reels, shorts, carousels, whole profiles) must work; then Media Tools; then lyrics and translation. AI is optional and only used for speech, lyric timing and translation. It downloads nothing without showing the size, source and license first, and it must also run on laptops without a graphics card. If something is not available, say so; never fake a result.

Do not add AI image or video generation. Those tools were removed before 1.0. Catalog items marked `retired` exist only so old downloads can be listed and deleted.

## Versions
Numbering started again at 1.0.0. Releases up to 5.3.1 cannot see 1.0.0 as an update, so it is installed once by hand over the old version. The installer keeps the same `AppId`, and the app keeps `http://127.0.0.1:5000`, because browser-stored preferences belong to that address.

## Architecture in one minute
- `ai_core/`: everything AI.
  - `hardware.py`: profiles `essentials / laptop / gpu_mid / gpu_high / gpu_ultra`.
  - `catalog.json`: pinned models with sha256, size, license and NC flags, plus bundles and recommendations per profile.
  - `models.py`: consent-gated installs, `ensure()` never downloads.
  - `gpu.py`: VRAM broker.
  - `engines.py`: Ollama and Built-in llama.cpp processes. The old ComfyUI install is only located so it can be removed.
  - `llm.py`: role router (`helper`, `translator`, `speech`).
  - `translate.py`: per-line routing: same-language lines kept, single-language lines → translator, mixed lines → helper.
  - `asr.py`: Whisper and vocal isolation. `onnx_runtime.py`: picks CUDA, DirectML or CPU for it.
- `routes_ai.py`: `/api/ai/*` (profile, catalog, notice, install, jobs, storage, engines, settings).
- `captions.py` + `static/captions.js`: Captions Studio. The translation record contract: `source = sha256(normalize_ws(text))`. The only writers are `setCueTranslation()` (JS) and `lyric_tracks.make_translation()` (Python).
- `download_support.py` + `app_local.py`: downloads, cookies (`/api/cookies/*`), history, gallery, updater.
- `static/ai_setup.js`: Setup wizard (`window.openAISetup`), AI Engines, Downloads & Storage, first-use notices (`window.ensureNoticeAccepted`).
- `app_exit.py`: which app windows are open, the "Exit or keep running?" decision and the full exit. `win_desktop.py`: its Windows parts (icon by the clock, dialog, processes), ctypes only.
- `own_window.py`: the app's own window (Microsoft Edge WebView2 through ctypes). It is hidden, not closed. Pages cannot call Python. Without WebView2, `open_desktop_window()` opens a browser window instead; test that with `MEDIA_GRABBER_WINDOW=browser`.
- `quick_download.py`: "Download copied link" from the icon by the clock.
- `storage_utils.py`: atomic JSON writes with Windows retry.
- `safe_update.py` + `release_manifest.json`: OTA updates. Updates that change any `requirements*.txt` are refused; those need the full installer.

## Rules that must keep holding
1. **Never fake AI output**, and never report success without a real result.
2. **No silent downloads.** Only `ai_core.models.start_install(item, accept_license=True)` downloads, after the user saw the notice.
3. **Lyrics never go to the cloud** unless the user explicitly chooses a cloud action. Keep the Ollama locality guard.
4. **Never modify or delete user media, projects, history or credentials.** Migrations write a backup first.
5. **Bump the version on every change:**
   - File: `APP_VERSION` in `app_local.py`. `build_staging.py` gives it to the installer.
   - If a shipped file is removed, add it to `[InstallDelete]` in `installer.iss`.
   - Add a CHANGELOG entry.
   - Commit, create the tag `vX.Y.Z` and push both.
6. Add a regression test for every fix, and keep the full suite green.
7. The UI uses the shared style in `static/app.css`.
