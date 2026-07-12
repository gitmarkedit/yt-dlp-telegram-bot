"""Error tracking: structured logs, stats, admin alerts."""

from __future__ import annotations

import json
import logging
import traceback
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import ADMIN_USER_IDS, ERROR_LOG_FILE, NOTIFY_ON_ERROR

log = logging.getLogger("ytdlp-bot.errors")

MAX_RECENT = 50
MAX_MESSAGE_LEN = 500
MAX_TRACEBACK_LEN = 2000


@dataclass
class ErrorRecord:
    ts: str
    action: str
    error_type: str
    message: str
    user_id: int | None = None
    username: str | None = None
    chat_id: int | None = None
    url: str | None = None
    preset: str | None = None
    traceback: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class ErrorTracker:
    log_file: Path = field(default_factory=lambda: ERROR_LOG_FILE)
    recent: list[ErrorRecord] = field(default_factory=list)
    by_action: Counter[str] = field(default_factory=Counter)
    by_type: Counter[str] = field(default_factory=Counter)
    total: int = 0

    def __post_init__(self) -> None:
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        exc: BaseException,
        *,
        action: str,
        user_id: int | None = None,
        username: str | None = None,
        chat_id: int | None = None,
        url: str | None = None,
        preset: str | None = None,
    ) -> ErrorRecord:
        tb = traceback.format_exc()
        if tb.strip() == "NoneType: None":
            tb = ""

        entry = ErrorRecord(
            ts=datetime.now(timezone.utc).isoformat(),
            action=action,
            error_type=type(exc).__name__,
            message=str(exc)[:MAX_MESSAGE_LEN],
            user_id=user_id,
            username=username,
            chat_id=chat_id,
            url=url,
            preset=preset,
            traceback=tb[:MAX_TRACEBACK_LEN] if tb else None,
        )

        self.total += 1
        self.by_action[action] += 1
        self.by_type[entry.error_type] += 1
        self.recent.append(entry)
        if len(self.recent) > MAX_RECENT:
            self.recent.pop(0)

        self._append_file(entry)
        log.error(
            "[%s] %s: %s (user=%s url=%s)",
            action,
            entry.error_type,
            entry.message,
            user_id,
            url or "-",
        )
        return entry

    def _append_file(self, entry: ErrorRecord) -> None:
        try:
            with self.log_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
        except OSError as e:
            log.warning("Cannot write error log: %s", e)

    def summary_text(self) -> str:
        lines = [
            f"📊 <b>Ошибки бота</b>",
            f"Всего: {self.total}",
            "",
            "<b>По действиям:</b>",
        ]
        for action, count in self.by_action.most_common(10):
            lines.append(f"• {action}: {count}")

        lines.append("")
        lines.append("<b>По типам:</b>")
        for err_type, count in self.by_type.most_common(10):
            lines.append(f"• {err_type}: {count}")

        if self.recent:
            lines.append("")
            lines.append("<b>Последние:</b>")
            for entry in reversed(self.recent[-5:]):
                who = entry.username or entry.user_id or "?"
                lines.append(
                    f"• [{entry.action}] {entry.error_type}: "
                    f"{_esc(entry.message[:80])} ({who})"
                )
        return "\n".join(lines)

    async def notify_admins(self, bot, entry: ErrorRecord) -> None:
        if not NOTIFY_ON_ERROR or not ADMIN_USER_IDS:
            return

        text = (
            f"🚨 <b>Ошибка бота</b>\n"
            f"<b>Действие:</b> {_esc(entry.action)}\n"
            f"<b>Тип:</b> {_esc(entry.error_type)}\n"
            f"<b>Сообщение:</b> {_esc(entry.message[:300])}\n"
        )
        if entry.user_id:
            text += f"<b>Пользователь:</b> {entry.user_id}"
            if entry.username:
                text += f" (@{_esc(entry.username)})"
            text += "\n"
        if entry.url:
            text += f"<b>URL:</b> {_esc(entry.url[:200])}\n"
        if entry.preset:
            text += f"<b>Формат:</b> {_esc(entry.preset)}\n"

        for admin_id in ADMIN_USER_IDS:
            try:
                await bot.send_message(
                    chat_id=admin_id,
                    text=text,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
            except Exception as e:
                log.warning("Admin notify failed for %s: %s", admin_id, e)


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


tracker = ErrorTracker()