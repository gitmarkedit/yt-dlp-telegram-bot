# yt-dlp Telegram Bot

Telegram-бот для скачивания видео и аудио с YouTube и 1000+ сайтов. Построен на [yt-dlp](https://github.com/yt-dlp/yt-dlp) с удобным выбором формата прямо в чате.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python&logoColor=white)
![yt-dlp](https://img.shields.io/badge/yt--dlp-powered-red)
![Telegram](https://img.shields.io/badge/Telegram-Bot-26A5E4?logo=telegram&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

---

## Возможности

- **MP3 / MP4** — выбор качества кнопками: Best, 4K, 1080p, 720p, 480p, 360p
- **Аудио** — MP3 (лучшее / 320 / 192 kbps), M4A
- **Дополнительно** — субтитры (SRT), обложка (JPG)
- **Все форматы** — полный список форматов из yt-dlp
- **1000+ сайтов** — YouTube, TikTok, VK, Rutube, Instagram, Twitter/X и др.
- **Прогресс** — отображение скачивания в реальном времени
- **Ошибки** — журнал JSONL, статистика, уведомления админам (`/errors`)
- **Безопасность** — ограничение доступа по user ID, cookies, прокси

## Как это работает

```mermaid
sequenceDiagram
    participant U as Пользователь
    participant B as Telegram Bot
    participant Y as yt-dlp
    participant F as ffmpeg

    U->>B: Ссылка на видео
    B->>Y: extract_info()
    Y-->>B: Метаданные + превью
    B-->>U: Меню форматов (кнопки)
    U->>B: MP3 / 1080p / ...
    B->>Y: download()
    Y->>F: Конвертация (при необходимости)
    Y-->>B: Файл
    B-->>U: Отправка в чат
```

## Быстрый старт

### 1. Зависимости

```bash
brew install python yt-dlp ffmpeg
```

### 2. Установка

```bash
git clone https://github.com/gitmarkedit/yt-dlp-telegram-bot.git
cd yt-dlp-telegram-bot

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Конфигурация

```bash
cp .env.example .env
```

Откройте `.env` и укажите токен от [@BotFather](https://t.me/BotFather):

```env
BOT_TOKEN=your_bot_token_here
```

### 4. Запуск

```bash
chmod +x start.sh
./start.sh
```

Отправьте боту ссылку на видео — появится меню выбора формата.

## Переменные окружения

| Переменная | Обязательно | Описание |
|---|---|---|
| `BOT_TOKEN` | да | Токен Telegram-бота |
| `ALLOWED_USERS` | нет | ID пользователей через запятую (пусто = для всех) |
| `ADMIN_USER_IDS` | нет | ID админов для `/errors` и уведомлений |
| `NOTIFY_ON_ERROR` | нет | Уведомлять админов при ошибках (`true` / `false`) |
| `COOKIES_FILE` | нет | Путь к `cookies.txt` для приватных видео |
| `PROXY` | нет | Прокси (`socks5://127.0.0.1:1080`) |
| `MAX_UPLOAD_BYTES` | нет | Лимит отправки в Telegram (по умолчанию 50 MB) |
| `DOWNLOAD_DIR` | нет | Папка для временных файлов |
| `ERROR_LOG_FILE` | нет | Журнал ошибок (JSONL) |

## Команды бота

| Команда | Описание |
|---|---|
| `/start` | Приветствие и инструкция |
| `/help` | Справка |
| `/formats` | Список доступных пресетов |
| `/errors` | Статистика ошибок (только админы) |

## Структура проекта

```
yt-dlp-telegram-bot/
├── bot.py              # Telegram-бот, handlers, UI
├── downloader.py       # Обёртка yt-dlp, пресеты качества
├── error_tracker.py    # Журнал ошибок и уведомления
├── config.py           # Конфигурация из .env
├── start.sh            # Скрипт запуска
├── requirements.txt
├── .env.example
├── launchd/            # Автозапуск на macOS
├── downloads/          # Временные файлы (gitignored)
└── logs/               # Логи и errors.jsonl (gitignored)
```

## Автозапуск на macOS

```bash
# Отредактируйте пути в plist
cp launchd/com.mark.ytdlp-telegram-bot.plist.example \
   ~/Library/LaunchAgents/com.mark.ytdlp-telegram-bot.plist

launchctl load ~/Library/LaunchAgents/com.mark.ytdlp-telegram-bot.plist
```

Остановка:

```bash
launchctl unload ~/Library/LaunchAgents/com.mark.ytdlp-telegram-bot.plist
```

## Лимит 50 MB

Стандартный Telegram Bot API не отправляет файлы больше **50 MB**. Если видео тяжелее — бот скачает его на диск и пришлёт путь к файлу.

Для отправки файлов до **2 GB** можно поднять [локальный Bot API server](https://core.telegram.org/bots/api#using-a-local-bot-api-server).

## Cookies для YouTube

Для возрастных или приватных видео экспортируйте cookies из браузера (расширение «Get cookies.txt LOCALLY») и укажите в `.env`:

```env
COOKIES_FILE=/path/to/cookies.txt
```

## Отслеживание ошибок

Все ошибки записываются в `logs/errors.jsonl` в формате JSON Lines:

- действие (`fetch_info`, `download`, `send_file`)
- тип и текст ошибки
- user ID, URL, формат
- traceback

Админы получают уведомления в Telegram и могут посмотреть сводку командой `/errors`.

## Требования

- Python 3.11+
- yt-dlp
- ffmpeg
- macOS / Linux (протестировано на macOS Apple Silicon)

## Лицензия

[MIT](LICENSE)

## Автор

[gitmarkedit](https://github.com/gitmarkedit)