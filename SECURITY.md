# Security Policy & Release Verification

Media Grabber is a **100% open-source, local-first Windows desktop application**. Every line of Python and JavaScript shipped inside the Windows installer matches this repository, and the app operates without telemetry, analytics, or silent background downloads.

---

## 1. Verifying Your Download

Every release has a `SHA256SUMS` file next to the installer. Open PowerShell in your `Downloads` folder and run:

```powershell
Get-FileHash .\Media-Grabber-v1.0.2-Setup.exe -Algorithm SHA256
```

The result must match the value in that file.

### Why does Windows SmartScreen show "Windows protected your PC"?
Because this is a free, open-source project and the installer is not signed with a paid commercial EV/OV code-signing certificate, Windows SmartScreen displays its standard *"Unknown publisher"* prompt on first download.
- Verify the SHA-256 hash as shown above, then click **More info → Run anyway**.
- The installer runs strictly with **lowest user privileges** (`PrivilegesRequired=lowest` in [`installer.iss`](installer.iss)) and installs only into your user profile folder (`%LOCALAPPDATA%\Media Grabber`).

---

## 2. Built-In Security & Privacy Guarantees

1. **Localhost-Only Server (`127.0.0.1`)**:
   - The local UI server binds strictly to `127.0.0.1` (loopback), never `0.0.0.0`. No other computer or device on your local network can access it.
2. **Per-Session CSRF & Origin Protection**:
   - Every browser session is issued a cryptographic `X-Media-Token` (and checked for local `Origin`/`Referer` headers) on state-changing and sensitive API routes in [`app_local.py`](app_local.py), preventing external websites open in your browser from invoking local API actions.
3. **Filesystem Containment & Path Safety**:
   - Media serving, previewing, subtitle burning, and file operations validate paths through [`media_safety.py`](media_safety.py) (`contained_path`), blocking `..` path traversal and symlink escapes.
   - Deleted gallery files are sent to the **Windows Recycle Bin** (`send2trash`) rather than permanently erased.
4. **No Silent Downloads & Pinned SHA-256 Verification**:
   - The installer ships with **zero AI models**. Nothing AI-related downloads until you review its size, source, and license in **Settings → Subtitles & translation** and click Install.
   - All bundled runtimes ([`build_staging.py`](build_staging.py)) and catalog AI models ([`ai_core/catalog.json`](ai_core/catalog.json), [`ai_core/models.py`](ai_core/models.py)) are verified against pinned SHA-256 hashes before use.
5. **Safe In-App Updates & Rollback**:
   - OTA updates ([`safe_update.py`](safe_update.py)) validate every Python file with `ast.parse`, reject path traversal and symlinks, refuse dependency changes without the full installer, back up modified and retired files to `.updates/backup-*`, and automatically roll back on failure.
   - In-app download engine updates ([`download_support.py`](download_support.py)) allow only `yt-dlp` and `gallery-dl` (`--only-binary :all: --no-deps`), run a dry verification check in an isolated subprocess, and roll back to the previous pinned versions on failure.
   - User media, `history.json`, cookies, settings, custom fonts, models, and caption projects are strictly protected and never overwritten or deleted during updates.
6. **Credentials & Privacy**:
   - Song lyrics and captions never leave your PC. See [`docs/PRIVACY.md`](docs/PRIVACY.md).

---

## 3. Reporting a Security Issue

If you discover a security or privacy issue, please open a report on the [GitHub Issues page](https://github.com/NextGenInfluencer/ai-influencer-media-grabber/issues) (or use GitHub's private vulnerability reporting if enabled on the repository) with steps to reproduce.
