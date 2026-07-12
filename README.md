# XVD — X.com Video Downloader

Download videos from X.com (Twitter) in the best available quality, saved with
unique filenames built from the upload metadata
(`<upload_date>_<author>_<tweet_text_slug>_<tweet_id>.mp4`), with a chance to
review and edit the filename before saving.

**GUI:** https://humphreyaddy.github.io/x-video-downloader/

## How it works

X.com requires authenticated, non-CORS requests, so a purely static page can't
download videos by itself. XVD splits the work:

- `xvd.py` — a zero-dependency Python script (stdlib only) that shells out to
  [yt-dlp](https://github.com/yt-dlp/yt-dlp) for extraction. Runs as a CLI or
  as a tiny local API server.
- `docs/index.html` — the GUI, hosted on GitHub Pages (and also served
  locally). It talks to the local server at `http://localhost:8000`.

## Setup

```bash
git clone https://github.com/humphreyaddy/x-video-downloader
cd x-video-downloader
brew install yt-dlp        # or: pipx install yt-dlp
```

Requires Python 3.9+ (macOS system Python is fine) and `ffmpeg` if a merge is
ever needed (`brew install ffmpeg`).

## Usage

### GUI

```bash
python3 xvd.py --serve
```

Then open the [GitHub Pages GUI](https://humphreyaddy.github.io/x-video-downloader/)
or just `http://localhost:8000`. Paste a tweet URL → **Inspect** → review the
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

- All of X's progressive mp4 qualities are listed; the best is preselected
  and you can pick any other.
- Name collisions are auto-resolved with `_2`, `_3`, … suffixes.
- Multi-video tweets: only the first video is fetched.
- Age-restricted/private tweets may need cookies; run yt-dlp manually with
  `--cookies-from-browser` for those.
- The server binds to `127.0.0.1` only — nothing is exposed to your network.
- Personal use only; respect X's Terms of Service and content owners' rights.
