#!/usr/bin/env python3
"""Telegram bot for yt-dlp downloads with format/quality selection."""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import (
    ADMIN_USER_IDS,
    ALLOWED_USERS,
    BOT_TOKEN,
    DOWNLOAD_DIR,
    MAX_UPLOAD_BYTES,
    NOTIFY_ON_ERROR,
)
from downloader import (
    PRESETS,
    DownloadResult,
    VideoInfo,
    download,
    extract_urls,
    fetch_info,
    format_duration,
    list_formats,
)
from error_tracker import tracker

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("ytdlp-bot")

# session_id -> {url, info, created}
SESSIONS: dict[str, dict] = {}
SESSION_TTL = 3600

MAIN_BUTTONS = [
    ("mp3_best", "🎵 MP3"),
    ("mp3_320", "🎵 MP3 320"),
    ("mp4_best", "📹 MP4 Best"),
    ("mp4_1080", "📹 1080p"),
    ("mp4_720", "📹 720p"),
    ("mp4_480", "📹 480p"),
    ("mp4_360", "📹 360p"),
    ("m4a", "🎧 M4A"),
    ("subs", "📝 Субтитры"),
    ("thumb", "🖼 Обложка"),
]
MORE_BUTTONS = [
    ("mp3_192", "🎵 MP3 192"),
    ("mp4_2160", "📹 4K"),
]


def _allowed(user_id: int) -> bool:
    return ALLOWED_USERS is None or user_id in ALLOWED_USERS


def _is_admin(user_id: int) -> bool:
    return user_id in ADMIN_USER_IDS


def _user_ctx(update: Update) -> dict:
    user = update.effective_user
    chat = update.effective_chat
    return {
        "user_id": user.id if user else None,
        "username": user.username if user else None,
        "chat_id": chat.id if chat else None,
    }


async def _track(
    exc: BaseException,
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    action: str,
    url: str | None = None,
    preset: str | None = None,
) -> None:
    ctx = _user_ctx(update)
    entry = tracker.record(
        exc,
        action=action,
        url=url,
        preset=preset,
        **ctx,
    )
    await tracker.notify_admins(context.bot, entry)


def _cleanup_sessions() -> None:
    now = time.time()
    expired = [k for k, v in SESSIONS.items() if now - v["created"] > SESSION_TTL]
    for k in expired:
        SESSIONS.pop(k, None)


def _new_session(url: str, info: VideoInfo) -> str:
    _cleanup_sessions()
    sid = secrets.token_hex(4)
    SESSIONS[sid] = {"url": url, "info": info, "created": time.time()}
    return sid


def _get_session(sid: str) -> dict | None:
    _cleanup_sessions()
    return SESSIONS.get(sid)


def _info_text(info: VideoInfo) -> str:
    lines = [
        f"🎬 <b>{_esc(info.title)}</b>",
        f"⏱ {format_duration(info.duration)}",
    ]
    if info.uploader:
        lines.append(f"👤 {_esc(info.uploader)}")
    if info.filesize_approx:
        mb = info.filesize_approx / (1024 * 1024)
        lines.append(f"📦 ~{mb:.1f} MB")
    if info.is_playlist and info.playlist_count:
        lines.append(f"📋 Плейлист: {info.playlist_count} видео")
    lines.append("\nВыберите формат:")
    return "\n".join(lines)


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _is_photo_message(query) -> bool:
    return bool(query.message and query.message.photo)


async def _clear_keyboard(query) -> None:
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except BadRequest:
        pass


async def _edit_menu(
    query,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Edit inline menu on photo (caption) or text message."""
    if _is_photo_message(query):
        await query.edit_message_caption(
            caption=text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )
    else:
        await query.edit_message_text(
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )


async def _reply_text_message(query, text: str, **kwargs):
    """Send a new text message; remove buttons from photo menu if needed."""
    if _is_photo_message(query):
        await _clear_keyboard(query)
    return await query.message.reply_text(text, parse_mode=ParseMode.HTML, **kwargs)


async def _start_progress(query, text: str):
    """Show download progress in a dedicated text message."""
    return await _reply_text_message(query, text)


def _main_keyboard(sid: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for key, label in MAIN_BUTTONS:
        row.append(InlineKeyboardButton(label, callback_data=f"d:{sid}:{key}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    more_row = [
        InlineKeyboardButton(label, callback_data=f"d:{sid}:{key}")
        for key, label in MORE_BUTTONS
    ]
    more_row.append(
        InlineKeyboardButton("📋 Все форматы", callback_data=f"f:{sid}:list")
    )
    rows.append(more_row)
    rows.append([InlineKeyboardButton("❌ Отмена", callback_data=f"x:{sid}")])
    return InlineKeyboardMarkup(rows)


def _formats_keyboard(sid: str, formats: list[dict[str, str]]) -> InlineKeyboardMarkup:
    session = SESSIONS.get(sid)
    if session is not None:
        session["formats"] = formats
    rows: list[list[InlineKeyboardButton]] = []
    for i, fmt in enumerate(formats):
        label = fmt["label"][:60]
        rows.append(
            [
                InlineKeyboardButton(
                    label,
                    callback_data=f"d:{sid}:i:{i}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data=f"b:{sid}")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not _allowed(update.effective_user.id):
        return
    await update.message.reply_text(
        "👋 <b>yt-dlp бот</b>\n\n"
        "Отправьте ссылку на видео (YouTube, TikTok, Instagram и 1000+ сайтов).\n"
        "Бот покажет меню выбора MP3/MP4 и качества.\n\n"
        "<b>Команды:</b>\n"
        "/help — справка\n"
        "/formats — подсказка по качеству",
        parse_mode=ParseMode.HTML,
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not _allowed(update.effective_user.id):
        return
    await update.message.reply_text(
        "📖 <b>Как пользоваться</b>\n\n"
        "1. Вставьте ссылку в чат\n"
        "2. Выберите формат кнопкой\n"
        "3. Дождитесь файла\n\n"
        "<b>Поддерживается:</b> YouTube, VK, Rutube, TikTok, Twitter/X, "
        "SoundCloud, Twitch, Reddit и др. (всё что умеет yt-dlp).\n\n"
        f"<b>Лимит отправки:</b> {MAX_UPLOAD_BYTES // (1024*1024)} MB "
        "(ограничение Telegram Bot API).\n\n"
        "<b>Переменные окружения:</b>\n"
        "• COOKIES_FILE — cookies.txt для приватных видео\n"
        "• PROXY — прокси (socks5://...)\n"
        "• ALLOWED_USERS — ID через запятую (только вы)",
        parse_mode=ParseMode.HTML,
    )


async def formats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not _allowed(update.effective_user.id):
        return
    lines = ["🎛 <b>Доступные пресеты:</b>\n"]
    for key, preset in PRESETS.items():
        lines.append(f"• {preset['label']} (<code>{key}</code>)")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def errors_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not _is_admin(update.effective_user.id):
        await update.message.reply_text("Команда только для администраторов.")
        return
    await update.message.reply_text(
        tracker.summary_text(),
        parse_mode=ParseMode.HTML,
    )


async def global_error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    exc = context.error
    if exc is None:
        return
    tg_update = update if isinstance(update, Update) else None
    entry = tracker.record(
        exc,
        action="unhandled",
        user_id=tg_update.effective_user.id if tg_update and tg_update.effective_user else None,
        username=tg_update.effective_user.username if tg_update and tg_update.effective_user else None,
        chat_id=tg_update.effective_chat.id if tg_update and tg_update.effective_chat else None,
    )
    await tracker.notify_admins(context.bot, entry)
    log.exception("Unhandled error", exc_info=exc)


async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message or not _allowed(update.effective_user.id):
        return

    urls = extract_urls(update.message.text or "")
    if not urls:
        return

    url = urls[0]
    status = await update.message.reply_text("🔍 Анализирую ссылку...")

    try:
        info = await asyncio.to_thread(fetch_info, url)
        if isinstance(info, list):
            await status.edit_text(
                f"📋 Плейлист: {len(info)} видео.\n"
                "Отправьте ссылку на конкретное видео — плейлисты целиком пока не поддерживаются."
            )
            return

        sid = _new_session(url, info)
        keyboard = _main_keyboard(sid)

        if info.thumbnail:
            try:
                await update.message.reply_photo(
                    photo=info.thumbnail,
                    caption=_info_text(info),
                    parse_mode=ParseMode.HTML,
                    reply_markup=keyboard,
                )
                await status.delete()
                return
            except TelegramError:
                pass

        await status.edit_text(
            _info_text(info),
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )
    except Exception as e:
        await _track(e, update, context, action="fetch_info", url=url)
        await status.edit_text(f"❌ Ошибка: {_esc(str(e))}", parse_mode=ParseMode.HTML)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data or not query.from_user:
        return
    if not _allowed(query.from_user.id):
        await query.answer("Нет доступа", show_alert=True)
        return

    await query.answer()
    parts = query.data.split(":")
    action = parts[0]

    if action == "x":
        sid = parts[1]
        SESSIONS.pop(sid, None)
        if _is_photo_message(query):
            await _clear_keyboard(query)
            await _reply_text_message(query, "Отменено.")
        else:
            await query.edit_message_text("Отменено.")
        return

    if action == "b":
        sid = parts[1]
        session = _get_session(sid)
        if not session:
            await _reply_text_message(query, "Сессия истекла. Отправьте ссылку снова.")
            return
        info: VideoInfo = session["info"]
        await _edit_menu(
            query,
            _info_text(info),
            reply_markup=_main_keyboard(sid),
        )
        return

    if action == "f":
        sid = parts[1]
        session = _get_session(sid)
        if not session:
            await _reply_text_message(query, "Сессия истекла. Отправьте ссылку снова.")
            return
        loading = await _reply_text_message(query, "📋 Загружаю список форматов...")
        try:
            formats = await asyncio.to_thread(list_formats, session["url"])
            if not formats:
                await loading.edit_text("Форматы не найдены.")
                return
            await loading.edit_text(
                "Выберите формат yt-dlp:",
                reply_markup=_formats_keyboard(sid, formats),
            )
        except Exception as e:
            await _track(
                e, update, context,
                action="list_formats",
                url=session["url"],
            )
            await loading.edit_text(f"❌ {_esc(str(e))}", parse_mode=ParseMode.HTML)
        return

    if action == "d":
        sid = parts[1]
        session = _get_session(sid)
        if not session:
            await _reply_text_message(query, "Сессия истекла. Отправьте ссылку снова.")
            return

        url = session["url"]
        format_id = None
        preset_key = parts[2]
        if preset_key == "i" and len(parts) > 3:
            idx = int(parts[3])
            fmt_list = session.get("formats") or []
            if idx < len(fmt_list):
                format_id = fmt_list[idx]["format"]
            preset_key = "mp4_best"

        preset_label = PRESETS.get(preset_key, {}).get("label", format_id or preset_key)
        progress_msg = await _start_progress(
            query,
            f"⬇️ Скачиваю: <b>{_esc(preset_label)}</b>\n0%",
        )

        last_update = 0.0

        loop = asyncio.get_running_loop()

        def on_progress(pct: float, speed: str) -> None:
            nonlocal last_update
            now = time.time()
            if now - last_update < 2 and pct < 100:
                return
            last_update = now
            asyncio.run_coroutine_threadsafe(
                _safe_edit(
                    progress_msg,
                    f"⬇️ Скачиваю: <b>{_esc(preset_label)}</b>\n"
                    f"{pct:.0f}% · {speed}",
                ),
                loop,
            )

        try:
            result: DownloadResult = await asyncio.to_thread(
                download,
                url,
                preset_key,
                format_id=format_id,
                progress=on_progress,
            )
        except Exception as e:
            await _track(
                e, update, context,
                action="download",
                url=url,
                preset=preset_key,
            )
            await progress_msg.edit_text(f"❌ Ошибка: {_esc(str(e))}", parse_mode=ParseMode.HTML)
            return

        await _send_file(
            context, update, query.message.chat_id, progress_msg, result,
            url=url, preset=preset_key,
        )
        SESSIONS.pop(sid, None)


async def _safe_edit(msg, text: str) -> None:
    try:
        await msg.edit_text(text, parse_mode=ParseMode.HTML)
    except BadRequest:
        pass


async def _send_file(
    context: ContextTypes.DEFAULT_TYPE,
    update: Update,
    chat_id: int,
    progress_msg,
    result: DownloadResult,
    *,
    url: str | None = None,
    preset: str | None = None,
) -> None:
    size_mb = result.filesize / (1024 * 1024)

    if result.filesize > MAX_UPLOAD_BYTES:
        await progress_msg.edit_text(
            f"✅ Скачано ({size_mb:.1f} MB), но файл больше лимита Telegram "
            f"({MAX_UPLOAD_BYTES // (1024*1024)} MB).\n\n"
            f"📁 Файл на диске:\n<code>{result.filepath}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    await progress_msg.edit_text(f"📤 Отправляю ({size_mb:.1f} MB)...")

    caption = f"🎬 {_esc(result.title)}"
    path = result.filepath

    try:
        ext = result.ext.lower()
        if ext in ("mp3", "m4a", "opus", "ogg", "wav"):
            with path.open("rb") as f:
                await context.bot.send_audio(
                    chat_id=chat_id,
                    audio=f,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                    filename=path.name,
                )
        elif ext in ("srt", "vtt", "ass"):
            with path.open("rb") as f:
                await context.bot.send_document(
                    chat_id=chat_id,
                    document=f,
                    caption=caption,
                    filename=path.name,
                )
        else:
            with path.open("rb") as f:
                await context.bot.send_video(
                    chat_id=chat_id,
                    video=f,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                    supports_streaming=True,
                    filename=path.name,
                )
        await progress_msg.delete()
    except TelegramError as e:
        await _track(
            e, update, context,
            action="send_file",
            url=url,
            preset=preset,
        )
        await progress_msg.edit_text(
            f"❌ Не удалось отправить: {_esc(str(e))}\n"
            f"📁 Файл: <code>{path}</code>",
            parse_mode=ParseMode.HTML,
        )
    finally:
        _try_remove(path)


def _try_remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def main() -> None:
    log.info("Starting bot. Download dir: %s", DOWNLOAD_DIR)
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(30)
        .read_timeout(120)
        .write_timeout(120)
        .pool_timeout(30)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("formats", formats_cmd))
    app.add_handler(CommandHandler("errors", errors_cmd))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url),
    )
    app.add_error_handler(global_error_handler)

    log.info("Bot is running (polling)...")
    log.info(
        "Error tracking: admins=%s notify=%s log=%s",
        ADMIN_USER_IDS or "none",
        NOTIFY_ON_ERROR,
        tracker.log_file,
    )
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()