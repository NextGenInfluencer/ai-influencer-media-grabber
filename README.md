# Media Grabber

**Download YouTube videos, Instagram reels, TikToks, photos, carousels and whole profiles, then edit, caption, translate and organize them. A free Windows app that does the work on your own PC.**

[**Download for Windows**](https://github.com/NextGenInfluencer/ai-influencer-media-grabber/releases/latest) · [What's new](CHANGELOG.md) · [Privacy](docs/PRIVACY.md) · [Security](SECURITY.md)

![The Download screen with Instagram, YouTube and TikTok links, saved creators and the choices for a whole Instagram profile](assets/ui_downloader.png)

- **[Download](#download)** from YouTube, Instagram, TikTok, X, Pinterest and Vimeo, one post or a whole profile at a time.
- **[Media Tools](#media-tools)** to trim, reshape, shrink and convert videos, sound and pictures.
- **[Captions Studio](#captions-studio)** for captions, lyrics and translations, including songs that mix languages.
- **[Library](#library)** with everything you downloaded or made, and where each file is.
- **[Metadata Cleaner](#metadata-cleaner)** to remove location, device and other private details.

There is no account and no subscription. The pictures on this page show sample files.

## Download

Paste one link or many. You see each one before you download it.

- **YouTube videos, Shorts, playlists and channels,** as video or as MP3 when you only want the sound. A [whole playlist](#a-youtube-playlist-as-mp3) can become a music folder.
- **A post link gets that post, and a profile link gets everything.** For less, choose **Photos only**, **All videos**, **Reels only** or **Pick posts**.
- **Instagram profiles are sorted for you** into Reels, Photos and Carousels, with one folder for each carousel.
- **Save the creators you follow.** **Get new posts** downloads only what you don't have yet, and **Check all** does it for everyone on your list. Nothing is checked until you press a button.
- **Pick the quality,** up to 4K where the site offers it.
- **Extras** can save a cover image, find the song's name, convert to H.264 for editing apps, or write a transcript and subtitles.
- **Private or age-restricted posts** that your own account can see work with your Firefox login or an imported `cookies.txt` file.

![Picking posts from an Instagram profile, with filters for reels, photos and carousels](assets/ui_profile.png)

### A YouTube playlist as MP3

1. Paste the link of a playlist and set **Quality** to **Sound only (MP3)**.
2. Keep the playlist's name for the folder, or type your own.
3. Press **Download**.

The songs are saved in `Music\<name>`, numbered in playlist order, with the title, artist, album and cover picture in each file. The album is the folder's name. Download the playlist again later and you get only the songs you don't have yet. Private and deleted videos are left out.

A playlist downloaded as video goes to `YouTube\<name>` instead.

If the link is for one video in a playlist, choose **Only this video** or **Whole playlist**.

Sites change often, so a download that worked yesterday can fail today. When newer download tools are out, the app shows an **Update** button.

## Media Tools

Open any video, song or picture from your PC. Your original file isn't changed.

- **Trim** by dragging the ends of the bar, or type the times.
- **Change the shape** to 9:16, 16:9, 1:1 or 4:5, and cut the edges off or add black or blurred bars.
- **Follow a face** when you turn a wide video into a vertical one. Choose who to follow, or stack two people.
- **Make it smaller,** or export as MP4, MOV, MKV, GIF, MP3, WAV, PNG or JPG.
- **Add a look or a sound effect,** such as vintage film, slowed and reverb, or less background noise.
- **Add subtitles** to the video, or save them as a file.

![Media Tools with a video, the trim bar and the settings for shape and file](assets/ui_converter.png)

## Captions Studio

Make captioned reels, shorts and lyric videos. Your lines are on the left, the video is in the middle, and the timeline is below.

- **Get the words** by letting the app listen, by pasting the lyrics so it matches them to the singing, or from an SRT or LRC file.
- **Translate every line on your PC.** The translation sits under each line, and you can show the original, the translation or both on the video.
- **Mixed languages are fine.** A song can switch between Korean, Greek and English, even in the middle of a line.
- **Sing along.** One switch adds Korean and Greek lyrics in English letters, such as "saranghae" for 사랑해, under each line. It works on any PC.
- **You stay in charge.** Translations you wrote yourself are never replaced, and lines the app is unsure about are marked for you to check.
- **Not happy with a line?** With two translation models installed, **Another version** shows how the other one puts it.
- **Choose a look,** light up each word as it is sung, and drag captions on the video or the timeline.
- **Add** clips, music, titles, stickers and pictures.
- **Export** the video, or save the captions as SRT or ASS.

![Captions Studio with a sample song in English, Korean and Greek, and an English translation under each line](assets/ui_captions.png)

Automatic captions, timing and translations can be wrong, so listen through once before you post.

## Library

Everything you downloaded or made is in one place. Browse by creator, search, like files, reopen projects and look back through your history. Every file shows where it is saved, with a button that opens its folder.

![The Library with downloads and exports from today](assets/ui_gallery.png)

Your files are in `Documents\Media Grabber`:

| What | Folder |
| --- | --- |
| Instagram downloads | `Instagram\<creator>\Reels`, `Photos` or `Carousels\<post>` |
| YouTube playlists as MP3 | `Music\<playlist name>` |
| Other downloads | `<site>\<creator>` |
| Captions Studio videos | `Exports\Captions Studio` |
| Media Tools results | `Exports\Media Tools` |
| Cleaned files | `Exports\Cleaned files` |
| Saved frames | `Exports\Frames` |

The link, song name, post text and cover image of a download are in a `Details` folder next to it.

## Metadata Cleaner

Photos and videos can carry your location, your device, your name and the date. **Privacy only** removes these without lowering the quality, and works with iPhone HEIC photos too. It keeps labels that say a file was made with AI.

**Original clean** is the older mode. It crops, filters and re-encodes the file, so the picture changes slightly.

Clean one file, many or a whole folder. The cleaned copies are saved separately.

![Metadata Cleaner with Privacy only selected](assets/ui_cleaner.png)

## Install

You need Windows 10 or 11 (64-bit). Everything else is included.

1. Download **`Media-Grabber-v1.0.1-Setup.exe`** from the [latest release](https://github.com/NextGenInfluencer/ai-influencer-media-grabber/releases/latest) and run it. It doesn't need administrator rights.
2. Open **Media Grabber** from your desktop or the Start menu.

**Windows may say "Windows protected your PC"** because the installer isn't signed with a paid certificate. To check your download, run `Get-FileHash .\Media-Grabber-v1.0.1-Setup.exe` in PowerShell and compare the result with the `SHA256SUMS` file on the release page. Then choose **More info** and **Run anyway**. [More about security](SECURITY.md).

**Already have an earlier version?** Install over it without uninstalling first. Your downloads, projects and history stay. Versions before 1.0.0 can't offer this one by themselves, because its number is lower.

### Subtitles and translation

These need extra files that aren't in the installer. The first time you use them, the app suggests what suits your PC and shows the size and license of each item. Nothing is downloaded until you agree. You can remove it again in **Settings**.

They work on any PC, but are faster and more accurate with an NVIDIA graphics card. Whisper writes down the words. Gemma 4 translates on PCs with a strong graphics card, and other PCs get a lighter model.

## Your privacy

Your files, captions and lyrics stay on your PC. The app goes online to download what you ask for, to check for updates, and for features that need it, such as finding a song's name or searching for free stock video. [The full list](docs/PRIVACY.md).

Only download and share what you have the right to use. See [Responsible use](docs/RESPONSIBLE_USE.md).

<details>
<summary><h2>For developers</h2></summary>

You need Windows, Python 3.13 (64-bit), Node.js 26 or newer, and Git.

```powershell
git clone https://github.com/NextGenInfluencer/ai-influencer-media-grabber.git
cd ai-influencer-media-grabber
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python app_local.py
```

FFmpeg comes with the Python packages. Subtitles and translation can be set up inside the app, or with `python -m assets.ai_setup --install`, which lists every package and asks before it installs.

Run the checks:

```powershell
python -m unittest discover -s tests -v
node tests/test_stream.js
node tests/test_caption_timing.js
npm ci; npm run lint:inline
```

Build the installer with Inno Setup 6 installed:

```powershell
python build_staging.py
```

More: [handoff notes](docs/HANDOFF.md), [architecture](docs/v5-architecture.md), [checks on GitHub](docs/ci.md), [third-party notices](THIRD_PARTY_NOTICES.md).

</details>
