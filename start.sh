#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

if [[ -z "${BOT_TOKEN:-}" ]]; then
  echo "Ошибка: задайте BOT_TOKEN в .env (см. .env.example)" >&2
  exit 1
fi

exec ./venv/bin/python bot.py