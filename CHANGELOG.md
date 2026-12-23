# Changelog

## [v1.1.0] - Unreleased

### The app has its own window
- Media Grabber no longer opens in a Chrome or Edge window. It looks the same, and has its own place and icon in the taskbar.
- Clicking X asks while the window stays open. **Cancel** changes nothing, so your links, text and unsaved captions are still there.
- **Keep running** only hides the window. Links that wait in the download list go on, and the window comes back as you left it.
- **Exit** also tells you when captions are not saved or links are still waiting.
- The window opens at its last size and place.
- Choices such as quality, extras and caption style are taken over once from version 1.0.2.
- The window uses Microsoft Edge WebView2, which is part of Windows 11. On a PC without it, the app still opens in the browser as before, and Settings shows where to get it.

## [v1.0.2] - 2026-12-23

### Fixed
- The question after closing the window now comes right away, not a second or two later.
- Clicking the icon next to the clock more than once, or double-clicking the shortcut, no longer opens several windows. An open window comes to the front, and a window that is still starting is waited for.
- The list of sites says **Twitter / X** next to the logo, so it no longer looks like two X's.

### Added
- **Cancel** in the question opens the window again on the screen you were on. Pressing Esc or closing the question does the same.

## [v1.0.1] - 2026-12-23

### Closing the app
- Closing the window now asks **Exit Media Grabber?** with **Exit** and **Keep running**, and can remember your choice. Change it later in **Settings > When I close the window**.
- **Exit** ends everything: the window, the app in the background, its icon and its helper programs. Ollama stays open, but the models this app loaded are released.
- If a download, export, installation or update is still running, the question says so first. **Quit Media Grabber** in Settings can now stop the work and quit too.
- A download, or a run of the Metadata Cleaner, now goes on when you close the window and keep the app running. Before, closing the window stopped it.

### Icon next to the clock
- While the app runs, its icon is next to the clock, under the ^ arrow. Hover to see if something is running. Click it to open the app.
- Right-click it for **Open Media Grabber**, **Download copied link**, **Open downloads folder** and **Exit**.
- **Download copied link** downloads the post or video you copied without opening the app, and shows a notification when it starts and when it is done. A link to a profile or playlist opens the Download screen with the link filled in, so you can choose first.

### Installing
- Installing an update or uninstalling now closes the app first, also when it is only running next to the clock.

## [v1.0.0] - 2026-12-23

The first version of Media Grabber. It starts again from the tools that are used every day.

### What it does
- **Download:** single posts, reels, shorts, videos, carousels and whole profiles from Instagram, TikTok, YouTube and other sites. Posts you already have are skipped.
- **YouTube playlists as MP3:** saved in `Music/<name>`, numbered and tagged, and only new songs are fetched next time.
- **Saved creators:** keep a profile as a card and download only what is new since last time.
- **Media Tools:** trim, crop, resize, compress, convert and add effects or subtitles.
- **Captions Studio:** captions, lyrics and translation on your own PC, with the translation under each line and Korean and Greek lyrics in English letters for singing along.
- **Metadata Cleaner:** remove private details from files without re-encoding, or use the original deeper clean.
- **Library:** everything you downloaded or made, on one screen, with the folder it is in.

### Coming from an earlier version
- Install 1.0.0 over the version you have, without uninstalling it first. The older app does not offer it, because it sees 1.0.0 as a lower number.
- Downloads, projects, history, fonts, logins and models in `Documents/Media Grabber` stay where they are.
- The installer removes program files the app no longer uses, and the shortcuts with the old name.
- The app is now called Media Grabber.
- These tools are gone: AI Video Studio, Face Swap, Characters, Copilot, AI Narrator, AI Backdrop, Scene Prompt, Smart SEO & Hooks, cloud AI keys, Lineage Map, VRAM controls, Laptop Mode, Kling Prep and Carousel Studio. Downloading carousels stays.
- The optional AI Engine Pack no longer downloads packages that only those tools used.
- The download tools are up to date: yt-dlp 2026.12.12 and gallery-dl 1.32.23.
