import os
from pathlib import Path

BOT_TOKEN = os.environ["BOT_TOKEN"]

BASE_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = Path(os.getenv("DOWNLOAD_DIR", BASE_DIR / "downloads"))
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Telegram Bot API upload limit (50 MB). Use local Bot API server for up to 2 GB.
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", 50 * 1024 * 1024))

# Comma-separated Telegram user IDs. Empty = open to everyone.
_allowed = os.getenv("ALLOWED_USERS", "").strip()
ALLOWED_USERS: set[int] | None = (
    {int(x.strip()) for x in _allowed.split(",") if x.strip()} if _allowed else None
)

COOKIES_FILE = os.getenv("COOKIES_FILE", "").strip() or None
PROXY = os.getenv("PROXY", "").strip() or None

# yt-dlp concurrency
CONCURRENT_FRAGMENTS = int(os.getenv("CONCURRENT_FRAGMENTS", "4"))

# Error tracking
ERROR_LOG_FILE = Path(os.getenv("ERROR_LOG_FILE", BASE_DIR / "logs" / "errors.jsonl"))
ERROR_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

_admin = os.getenv("ADMIN_USER_IDS", "").strip()
ADMIN_USER_IDS: set[int] = (
    {int(x.strip()) for x in _admin.split(",") if x.strip()} if _admin else set()
)
NOTIFY_ON_ERROR = os.getenv("NOTIFY_ON_ERROR", "true").lower() in ("1", "true", "yes")