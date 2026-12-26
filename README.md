# XVD — Video Downloader (X · YouTube · TikTok · Instagram · Facebook · Bluesky)

Download videos from X.com (Twitter), YouTube, TikTok, Instagram, Facebook,
and Bluesky in the best available quality, saved with unique filenames built
from the upload metadata (`<upload_date>_<author>_<caption_slug>_<video_id>.mp4`),
with a chance to review and edit the filename before saving.

**GUI:** https://humphreyaddy.github.io/x-video-downloader/

## How it works

X.com requires authenticated, non-CORS requests, so a purely static page can't
download videos by itself. XVD splits the work:

- `xvd.py` — a zero-dependency Python script (stdlib only) that shells out to
  [yt-dlp](https://github.com/yt-dlp/yt-dlp) for extraction. Runs as a CLI or
  as a tiny local API server.
- `docs/index.html` — the GUI, hosted on GitHub Pages (and also served
  locally). It talks to the local server at `http://localhost:8791`.

## Setup

```bash
git clone https://github.com/humphreyaddy/x-video-downloader
cd x-video-downloader
brew install yt-dlp        # or: pipx install yt-dlp
```

Requires Python 3.9+ (macOS system Python is fine) and `ffmpeg` if a merge is
ever needed (`brew install ffmpeg`).

## Mac app

```bash
./app/build.sh
```

Builds `XVD.app` and installs it in `/Applications`. The app starts and stops
its own backend on a free port and carries its own copy of the code. It needs
Homebrew's `yt-dlp` and `ffmpeg`, and updates `yt-dlp` through Homebrew at most
once a day, because sites change and old versions stop working. Re-run the
script after changing the code.

## Usage

### GUI

```bash
python3 xvd.py --serve
```

Then open the [GitHub Pages GUI](https://humphreyaddy.github.io/x-video-downloader/)
or just `http://localhost:8791`. Paste a video URL → **Inspect** → review the
metadata, pick a quality, and edit the proposed filename → **Download**.
Videos are saved to your `~/Downloads` folder.

### CLI

```bash
python3 xvd.py "https://x.com/user/status/1234567890"
```

Shows the metadata and suggested filename, lets you accept (Enter) or type a
new one, then downloads. Add `-y` to skip the prompt.

### Self-check

```bash
python3 xvd.py --selftest
```

## Notes & limits

- Supported sites: X/Twitter, YouTube (incl. Shorts, youtu.be), TikTok,
  Instagram (posts/reels), Facebook (incl. fb.watch), Bluesky.
- X: all progressive mp4 qualities are listed. Other sites: one option per
  resolution; video+audio are merged to mp4 (needs `ffmpeg` for >360p YouTube).
- Bluesky accepts either a post link (`bsky.app/profile/.../post/...`) — full
  metadata plus a progressive best-quality mp4 — or a copied video address
  (`video.bsky.app/...`, from right-click → copy video address on the player)
  — works too, but with no author/caption metadata since it's a raw stream URL.
- Downloads resume automatically: retrying a URL that was interrupted
  continues the same partial file instead of starting over, as long as the
  suggested filename isn't changed between attempts.
- Name collisions are auto-resolved with `_2`, `_3`, … suffixes.
- YouTube playlists: the GUI lists every video so you can download all or some,
  into `~/Downloads/<playlist name>/`. Running it again skips finished videos.
  The CLI, and multi-video posts on other sites, fetch one video only.
- The default quality is the best one QuickTime can play. Higher ones that
  need another player are marked "needs VLC".
- Private, age-restricted, or login-walled videos (common on Instagram and
  Facebook) may need cookies; run yt-dlp manually with
  `--cookies-from-browser` for those.
- The server binds to `127.0.0.1` only — nothing is exposed to your network.
- Personal use only; respect each platform's Terms of Service and content
  owners' rights.
