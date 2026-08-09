#!/usr/bin/env python3
"""XVD - video downloader for X/Twitter, YouTube, Facebook, Instagram, TikTok, Bluesky.

Fetches video metadata via yt-dlp, proposes a unique filename built
from the upload metadata, lets you review/edit it, then downloads the video
in the best available quality.

Usage:
    python3 xvd.py <video-url>        # interactive CLI download
    python3 xvd.py --serve            # start local API + GUI on :8000
    python3 xvd.py --selftest         # run built-in checks
"""
import argparse
import os
import html
import json
import logging
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("xvd")

ROOT = Path(__file__).resolve().parent
DOWNLOAD_DIR = Path.home() / "Downloads"
DOCS_DIR = ROOT / "docs"
DEFAULT_PORT = 8000
INFO_TIMEOUT = 120
DOWNLOAD_TIMEOUT = 3600  # server mode only; CLI streams with no limit
SLUG_MAX_LEN = 60

# hostname allowlist — path validation is yt-dlp's job
# bsky.app also covers video.bsky.app (copy-address CDN links) and
# bsky.dev covers main.bsky.dev via the optional subdomain prefix below.
SUPPORTED_URL_RE = re.compile(
    r"^https?://([\w-]+\.)?(x\.com|twitter\.com|youtube\.com|youtu\.be|"
    r"facebook\.com|fb\.watch|instagram\.com|tiktok\.com|bsky\.app|bsky\.dev)/\S+", re.I)
# Platforms whose http(s) formats are already-merged progressive mp4s, so the
# best one should be picked directly instead of the bv*+ba merge path.
# Deliberately excludes video.bsky.app copy-address links (HLS-only, no
# progressive format) — those fall through to the per-height branch instead.
PROGRESSIVE_URL_RE = re.compile(
    r"^https?://(www\.)?((x|twitter)\.com|bsky\.app|main\.bsky\.dev)/", re.I)
UNSUPPORTED_MSG = ("Unsupported URL — supported: X/Twitter, YouTube, Facebook, "
                    "Instagram, TikTok, Bluesky")


def sanitize(text: str) -> str:
    """Reduce arbitrary tweet text to a safe filename slug."""
    text = re.sub(r"https?://\S+", "", text)          # drop links
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"[\s_-]+", "_", text).strip("_")
    return text[:SLUG_MAX_LEN].rstrip("_") or "video"


def suggest_filename(meta: dict) -> str:
    """Build a unique name from upload metadata: date_author_slug_tweetid.mp4."""
    date = meta.get("upload_date") or "nodate"
    author = sanitize(meta.get("uploader_id") or meta.get("uploader") or "unknown")
    slug = sanitize(meta.get("title") or "")
    vid = meta.get("id") or "noid"
    return f"{date}_{author}_{slug}_{vid}.mp4"


def fetch_metadata(url: str) -> dict:
    """Return yt-dlp metadata for the first video at the URL."""
    if not SUPPORTED_URL_RE.match(url.strip()):
        raise ValueError(UNSUPPORTED_MSG)
    # ponytail: first video only; multi-video posts need a --playlist-items sweep
    cmd = ["yt-dlp", "--dump-json", "--no-download", "--playlist-items", "1", url.strip()]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=INFO_TIMEOUT)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip().splitlines()[-1] if result.stderr else "yt-dlp failed")
    return json.loads(result.stdout.splitlines()[0])


def quality_options(meta: dict, progressive: bool = True) -> list:
    """Selectable qualities, best first.

    Progressive-first platforms (X, Bluesky post links): progressive http
    mp4s (video+audio) listed by real format_id.
    Others: one option per distinct height with synthetic id "h<height>",
    resolved to a bv*+ba selector at download time.
    """
    if progressive:
        opts = [
            {
                "format_id": f["format_id"],
                "resolution": f"{f.get('width')}x{f.get('height')}",
                "tbr": f.get("tbr"),
                "filesize_approx": f.get("filesize_approx"),
            }
            for f in meta.get("formats", [])
            if f.get("height") and f.get("protocol") in ("http", "https")
        ]
        opts.sort(key=lambda o: o["tbr"] or 0, reverse=True)
        return opts
    best_per_height: dict = {}
    for f in meta.get("formats", []):
        h = f.get("height")
        if not h or f.get("vcodec") in (None, "none"):
            continue
        cur = best_per_height.get(h)
        if cur is None or (f.get("tbr") or 0) > (cur.get("tbr") or 0):
            best_per_height[h] = f
    opts = [
        {
            "format_id": f"h{h}",
            "resolution": f"{f.get('width')}x{h}" if f.get("width") else f"{h}p",
            "tbr": f.get("tbr"),
            "filesize_approx": f.get("filesize_approx"),
        }
        for h, f in best_per_height.items()
    ]
    opts.sort(key=lambda o: int(o["format_id"][1:]), reverse=True)
    return opts


def metadata_summary(url: str) -> dict:
    """Subset of metadata the CLI/GUI shows, plus the suggested filename."""
    meta = fetch_metadata(url)
    return {
        "formats": quality_options(meta, progressive=bool(PROGRESSIVE_URL_RE.match(url.strip()))),
        "id": meta.get("id"),
        "title": meta.get("title"),
        "description": html.unescape(meta.get("description") or "")[:280],
        "uploader": meta.get("uploader"),
        "uploader_id": meta.get("uploader_id"),
        "upload_date": meta.get("upload_date"),
        "duration": meta.get("duration"),
        "resolution": f"{meta.get('width')}x{meta.get('height')}" if meta.get("width") else None,
        "like_count": meta.get("like_count"),
        "repost_count": meta.get("repost_count"),
        "view_count": meta.get("view_count"),
        "suggested_filename": suggest_filename(meta),
    }


def unique_path(name: str) -> Path:
    """downloads/<name>, adding _2, _3... if it already exists."""
    name = Path(name).name  # strip any path components from user input
    if not name.endswith(".mp4"):
        name += ".mp4"
    path = DOWNLOAD_DIR / name
    n = 2
    while path.exists():
        path = DOWNLOAD_DIR / f"{Path(name).stem}_{n}.mp4"
        n += 1
    return path


def build_selector(url: str, format_id: str = "") -> str:
    """yt-dlp -f selector for the platform and chosen quality.

    Progressive-first (X, Bluesky post links): "b" first — their progressive
    http mp4s carry audio and are the true best quality; bestvideo*+bestaudio
    wrongly favors low-bitrate HLS fragments because these sites report http
    formats with unknown codecs.
    Others: bv*+ba merge (YouTube's best qualities are video-only DASH),
    capped at the chosen height for synthetic "h<height>" ids.
    """
    if PROGRESSIVE_URL_RE.match(url.strip()):
        return f"{format_id}/b/bv*+ba" if format_id else "b/bv*+ba"
    m = re.fullmatch(r"h(\d+)", format_id)
    if m:
        h = m.group(1)
        return f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b"
    return "bv*+ba/b"


def download(url: str, filename: str, stream: bool = False, format_id: str = "") -> Path:
    """Download the chosen (default: best) quality as mp4 to ~/Downloads.

    stream=True (CLI) shows yt-dlp progress live and has no time limit;
    stream=False (server) captures output with a hard timeout.
    """
    if not SUPPORTED_URL_RE.match(url.strip()):
        raise ValueError(UNSUPPORTED_MSG)
    if format_id and not re.fullmatch(r"[\w.+-]+", format_id):
        raise ValueError("Invalid format id")
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    out = unique_path(filename)
    selector = build_selector(url, format_id)
    cmd = [
        # --continue is yt-dlp's default; made explicit so a retry with the
        # same output path (see unique_path) always resumes an interrupted
        # download instead of silently depending on that default.
        "yt-dlp", "--continue", "--playlist-items", "1",
        "-f", selector,
        "--merge-output-format", "mp4",
        "-o", str(out), url.strip(),
    ]
    if stream:
        result = subprocess.run(cmd)
    else:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=DOWNLOAD_TIMEOUT)
    if result.returncode != 0 or not out.exists():
        err = getattr(result, "stderr", None)
        raise RuntimeError(err.strip().splitlines()[-1] if err else "download failed")
    return out


# ---------------------------------------------------------------- CLI

def run_cli(url: str, assume_yes: bool) -> None:
    logger.info("Fetching metadata...")
    info = metadata_summary(url)
    print(f"\n  Author:   {info['uploader']} (@{info['uploader_id']})")
    print(f"  Date:     {info['upload_date']}")
    print(f"  Title:    {info['title']}")
    print(f"  Duration: {info['duration']}s   Resolution: {info['resolution']}")
    fmts = info["formats"]
    fmt_id = fmts[0]["format_id"] if fmts else ""
    if fmts:
        print("\n  Qualities:")
        for i, f in enumerate(fmts, 1):
            size = f" · ~{f['filesize_approx'] / 1e6:.0f} MB" if f["filesize_approx"] else ""
            best = "  (best)" if i == 1 else ""
            print(f"    {i}. {f['resolution']} @ {f['tbr'] or '?'} kbps{size}{best}")
    if not assume_yes and len(fmts) > 1:
        pick = input(f"  Quality [1-{len(fmts)}, Enter=1]: ").strip()
        if pick.isdigit() and 1 <= int(pick) <= len(fmts):
            fmt_id = fmts[int(pick) - 1]["format_id"]
    print(f"\n  Suggested filename: {info['suggested_filename']}")
    name = info["suggested_filename"]
    if not assume_yes:
        entered = input("  Press Enter to accept, or type a new name: ").strip()
        if entered:
            name = entered
    logger.info("Downloading...")
    path = download(url, name, stream=True, format_id=fmt_id)
    size_mb = path.stat().st_size / 1e6
    print(f"\n  Saved: {path} ({size_mb:.1f} MB)")


# ---------------------------------------------------------------- Server

class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # CORS preflight
        self._send(204, {})

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            body = (DOCS_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/ping":
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
            url = data.get("url", "")
            if self.path == "/api/info":
                self._send(200, metadata_summary(url))
            elif self.path == "/api/download":
                path = download(url, data.get("filename") or "video.mp4",
                                format_id=data.get("format_id") or "")
                self._send(200, {"saved": str(path), "bytes": path.stat().st_size})
            else:
                self._send(404, {"error": "not found"})
        except (ValueError, RuntimeError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
            logger.error("Request failed: %s", exc)
            self._send(400, {"error": str(exc)})

    def log_message(self, fmt: str, *args: object) -> None:
        logger.info("%s %s", self.address_string(), fmt % args)


def run_server(port: int) -> None:
    bind_addr = os.environ.get("XVD_BIND", "127.0.0.1")
    logger.info("XVD server on http://%s:%d  (downloads -> %s)", bind_addr, port, DOWNLOAD_DIR)
    ThreadingHTTPServer((bind_addr, port), Handler).serve_forever()


# ---------------------------------------------------------------- Selftest

def selftest() -> None:
    assert sanitize("Hello, World! https://t.co/xyz #wow") == "Hello_World_wow"
    assert sanitize("") == "video"
    assert len(sanitize("a" * 200)) <= SLUG_MAX_LEN
    meta = {"upload_date": "20260101", "uploader_id": "nasa", "title": "Launch day!", "id": "123"}
    assert suggest_filename(meta) == "20260101_nasa_Launch_day_123.mp4"
    for good in (
        "https://x.com/nasa/status/123456",
        "https://twitter.com/nasa/status/123456",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ",
        "https://www.tiktok.com/@user/video/7123456789",
        "https://www.instagram.com/reel/Cabc123/",
        "https://fb.watch/abc123/",
        "https://www.facebook.com/user/videos/123456/",
        "https://bsky.app/profile/nasa.bsky.social/post/3l4omssdl632g",
        "https://main.bsky.dev/profile/nasa.bsky.social/post/3l4omssdl632g",
        "https://video.bsky.app/watch/did%3Aplc%3Aabc/cidvalue/playlist.m3u8",
    ):
        assert SUPPORTED_URL_RE.match(good), good
    assert not SUPPORTED_URL_RE.match("https://vimeo.com/123")
    assert not SUPPORTED_URL_RE.match("notaurl")
    assert PROGRESSIVE_URL_RE.match("https://x.com/nasa/status/123456")
    assert not PROGRESSIVE_URL_RE.match("https://www.youtube.com/watch?v=x")
    assert PROGRESSIVE_URL_RE.match("https://bsky.app/profile/nasa.bsky.social/post/3l4omssdl632g")
    assert not PROGRESSIVE_URL_RE.match("https://video.bsky.app/watch/did%3Aplc%3Aabc/cid/playlist.m3u8")
    assert unique_path("../evil.mp4").parent == DOWNLOAD_DIR
    fmts = quality_options({"formats": [
        {"format_id": "hls-350", "height": 720, "protocol": "m3u8_native", "tbr": 350},
        {"format_id": "http-2176", "width": 1280, "height": 720, "protocol": "https", "tbr": 2176},
        {"format_id": "http-256", "width": 480, "height": 270, "protocol": "https", "tbr": 256},
    ]})
    assert [f["format_id"] for f in fmts] == ["http-2176", "http-256"]
    fmts = quality_options({"formats": [
        {"format_id": "137", "width": 1920, "height": 1080, "vcodec": "avc1", "tbr": 4000},
        {"format_id": "248", "width": 1280, "height": 720, "vcodec": "vp9", "tbr": 1500},
        {"format_id": "136", "width": 1280, "height": 720, "vcodec": "avc1", "tbr": 1200},
        {"format_id": "140", "vcodec": "none", "tbr": 129},
    ]}, progressive=False)
    assert [f["format_id"] for f in fmts] == ["h1080", "h720"]
    assert fmts[1]["tbr"] == 1500
    assert build_selector("https://x.com/a/status/1", "http-2176") == "http-2176/b/bv*+ba"
    assert build_selector("https://youtu.be/abc", "h1080") == "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b"
    assert build_selector("https://youtu.be/abc") == "bv*+ba/b"
    assert build_selector("https://bsky.app/profile/a/post/1", "blob") == "blob/b/bv*+ba"
    print("selftest OK")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Video downloader for X/Twitter, YouTube, Facebook, Instagram, TikTok, Bluesky")
    parser.add_argument("url", nargs="?", help="video URL")
    parser.add_argument("--serve", action="store_true", help="run local API + GUI server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("-y", "--yes", action="store_true", help="accept suggested filename")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.selftest:
        selftest()
    elif args.serve:
        run_server(args.port)
    elif args.url:
        run_cli(args.url, args.yes)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
