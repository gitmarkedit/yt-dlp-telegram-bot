"""yt-dlp wrapper: metadata, format presets, download with progress."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import yt_dlp

from config import CONCURRENT_FRAGMENTS, COOKIES_FILE, DOWNLOAD_DIR, PROXY

ProgressCallback = Callable[[float, str], None]

# Preset keys used in inline keyboard callbacks
PRESETS: dict[str, dict[str, Any]] = {
    "mp3_best": {
        "label": "MP3 (лучшее качество)",
        "ext": "mp3",
        "opts": {
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "0",
                }
            ],
        },
    },
    "mp3_320": {
        "label": "MP3 320 kbps",
        "ext": "mp3",
        "opts": {
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "320",
                }
            ],
        },
    },
    "mp3_192": {
        "label": "MP3 192 kbps",
        "ext": "mp3",
        "opts": {
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        },
    },
    "mp4_best": {
        "label": "MP4 (лучшее)",
        "ext": "mp4",
        "opts": {
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best",
            "merge_output_format": "mp4",
        },
    },
    "mp4_2160": {
        "label": "MP4 4K",
        "ext": "mp4",
        "opts": {
            "format": (
                "bestvideo[height<=2160][ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo[height<=2160]+bestaudio/best[height<=2160]"
            ),
            "merge_output_format": "mp4",
        },
    },
    "mp4_1080": {
        "label": "MP4 1080p",
        "ext": "mp4",
        "opts": {
            "format": (
                "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
            ),
            "merge_output_format": "mp4",
        },
    },
    "mp4_720": {
        "label": "MP4 720p",
        "ext": "mp4",
        "opts": {
            "format": (
                "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo[height<=720]+bestaudio/best[height<=720]"
            ),
            "merge_output_format": "mp4",
        },
    },
    "mp4_480": {
        "label": "MP4 480p",
        "ext": "mp4",
        "opts": {
            "format": (
                "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo[height<=480]+bestaudio/best[height<=480]"
            ),
            "merge_output_format": "mp4",
        },
    },
    "mp4_360": {
        "label": "MP4 360p",
        "ext": "mp4",
        "opts": {
            "format": (
                "bestvideo[height<=360][ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo[height<=360]+bestaudio/best[height<=360]"
            ),
            "merge_output_format": "mp4",
        },
    },
    "m4a": {
        "label": "M4A (только аудио)",
        "ext": "m4a",
        "opts": {"format": "bestaudio[ext=m4a]/bestaudio/best"},
    },
    "subs": {
        "label": "Субтитры (SRT)",
        "ext": "srt",
        "opts": {
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitlesformat": "srt",
            "subtitleslangs": ["ru", "en", "uk", "all"],
        },
    },
    "thumb": {
        "label": "Обложка (JPG)",
        "ext": "jpg",
        "opts": {"skip_download": True, "writethumbnail": True},
    },
}

URL_RE = re.compile(
    r"https?://[^\s<>\"']+",
    re.IGNORECASE,
)


@dataclass
class VideoInfo:
    url: str
    title: str
    duration: int | None
    uploader: str | None
    thumbnail: str | None
    is_playlist: bool
    playlist_count: int | None
    webpage_url: str
    id: str
    filesize_approx: int | None
    description: str | None


@dataclass
class DownloadResult:
    filepath: Path
    title: str
    ext: str
    filesize: int


def extract_urls(text: str) -> list[str]:
    return [u.rstrip(".,);]") for u in URL_RE.findall(text)]


def _base_opts(out_dir: Path) -> dict[str, Any]:
    opts: dict[str, Any] = {
        "outtmpl": str(out_dir / "%(title).200B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": False,
        "concurrent_fragment_downloads": CONCURRENT_FRAGMENTS,
        "retries": 10,
        "fragment_retries": 10,
        "socket_timeout": 30,
    }
    if COOKIES_FILE:
        opts["cookiefile"] = COOKIES_FILE
    if PROXY:
        opts["proxy"] = PROXY
    return opts


def fetch_info(url: str, *, playlist: bool = False) -> VideoInfo | list[VideoInfo]:
    opts = _base_opts(DOWNLOAD_DIR)
    opts["noplaylist"] = not playlist
    opts["extract_flat"] = "in_playlist" if playlist else False

    with yt_dlp.YoutubeDL(opts) as ydl:
        data = ydl.extract_info(url, download=False)

    if data is None:
        raise ValueError("Не удалось получить информацию о видео")

    if playlist and data.get("_type") == "playlist":
        entries = data.get("entries") or []
        result: list[VideoInfo] = []
        for entry in entries:
            if entry is None:
                continue
            result.append(_entry_to_info(entry, url))
        return result

    return _entry_to_info(data, url)


def _entry_to_info(data: dict[str, Any], fallback_url: str) -> VideoInfo:
    return VideoInfo(
        url=data.get("webpage_url") or data.get("url") or fallback_url,
        title=data.get("title") or "Без названия",
        duration=data.get("duration"),
        uploader=data.get("uploader") or data.get("channel"),
        thumbnail=data.get("thumbnail"),
        is_playlist=data.get("_type") == "playlist",
        playlist_count=data.get("playlist_count"),
        webpage_url=data.get("webpage_url") or fallback_url,
        id=data.get("id") or "unknown",
        filesize_approx=data.get("filesize") or data.get("filesize_approx"),
        description=(data.get("description") or "")[:500] or None,
    )


def list_formats(url: str) -> list[dict[str, str]]:
    opts = _base_opts(DOWNLOAD_DIR)
    opts["listformats"] = True
    formats: list[dict[str, str]] = []

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if not info:
            return formats
        for f in info.get("formats") or []:
            fmt_id = f.get("format_id", "")
            ext = f.get("ext", "?")
            height = f.get("height")
            abr = f.get("abr")
            vcodec = f.get("vcodec", "none")
            acodec = f.get("acodec", "none")
            size = f.get("filesize") or f.get("filesize_approx")

            parts = [fmt_id, ext]
            if height:
                parts.append(f"{height}p")
            if abr:
                parts.append(f"{abr}kbps")
            if vcodec != "none":
                parts.append(f"v:{vcodec}")
            if acodec != "none":
                parts.append(f"a:{acodec}")
            if size:
                parts.append(f"~{size // (1024 * 1024)}MB")

            formats.append(
                {
                    "id": fmt_id,
                    "label": " ".join(parts),
                    "format": fmt_id,
                }
            )
    return formats[-20:]  # last 20 usually include best combined formats


def download(
    url: str,
    preset_key: str,
    *,
    format_id: str | None = None,
    progress: ProgressCallback | None = None,
    out_dir: Path | None = None,
) -> DownloadResult:
    target_dir = out_dir or DOWNLOAD_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    opts = _base_opts(target_dir)
    opts["noplaylist"] = True

    if format_id:
        opts["format"] = format_id
        ext_hint = PRESETS.get(preset_key, {}).get("ext", "mp4")
    elif preset_key in PRESETS:
        preset = PRESETS[preset_key]
        opts.update(preset["opts"])
        ext_hint = preset["ext"]
    else:
        raise ValueError(f"Неизвестный формат: {preset_key}")

    if progress:

        def hook(d: dict[str, Any]) -> None:
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                done = d.get("downloaded_bytes") or 0
                pct = (done / total * 100) if total else 0
                speed = d.get("speed") or 0
                speed_mb = f"{speed / (1024 * 1024):.1f} MB/s" if speed else "..."
                progress(pct, speed_mb)
            elif d["status"] == "finished":
                progress(100, "обработка...")

        opts["progress_hooks"] = [hook]

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if info is None:
            raise RuntimeError("Скачивание не удалось")

        filepath = Path(ydl.prepare_filename(info))

        # Postprocessors may change extension
        if preset_key.startswith("mp3") and filepath.suffix != ".mp3":
            candidates = list(target_dir.glob(f"*{info.get('id', '')}*.mp3"))
            if candidates:
                filepath = candidates[0]

        if preset_key == "subs":
            candidates = list(target_dir.glob(f"*{info.get('id', '')}*.srt"))
            filepath = candidates[0] if candidates else filepath

        if preset_key == "thumb":
            for ext in (".jpg", ".webp", ".png"):
                candidates = list(target_dir.glob(f"*{info.get('id', '')}*{ext}"))
                if candidates:
                    filepath = candidates[0]
                    break

        if not filepath.exists():
            # merged file naming
            stem = filepath.stem
            for p in target_dir.iterdir():
                if info.get("id", "") in p.name and p.suffix.lstrip(".") in (
                    ext_hint,
                    "mp4",
                    "m4a",
                    "webm",
                    "mkv",
                ):
                    filepath = p
                    break

        if not filepath.exists():
            raise FileNotFoundError("Файл не найден после скачивания")

        return DownloadResult(
            filepath=filepath,
            title=info.get("title") or "download",
            ext=filepath.suffix.lstrip("."),
            filesize=filepath.stat().st_size,
        )


def format_duration(seconds: int | None) -> str:
    if not seconds:
        return "?"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"