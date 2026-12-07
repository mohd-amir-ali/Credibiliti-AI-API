#!/bin/zsh
set -eu
cd "$(dirname "$0")"
if command -v uv >/dev/null 2>&1; then
  uv sync --frozen --no-dev
else
  if [[ ! -x .venv/bin/python ]]; then
    runtime=""
    for candidate in python3.12 python3.13 "$HOME/.local/bin/python3.12" "$HOME/.local/bin/python3.13"; do
      if command -v "$candidate" >/dev/null 2>&1; then runtime="$candidate"; break; fi
    done
    if [[ -z "$runtime" ]]; then
      print 'Install Python 3.12 or 3.13 from python.org, then open this launcher again.'
      read '?Press Return to close.'
      exit 1
    fi
    "$runtime" -m venv .venv
  fi
  if [[ ! -f .venv/.requirements-lock ]] || ! cmp -s requirements.txt .venv/.requirements-lock; then
    .venv/bin/python -m pip --version >/dev/null 2>&1 || .venv/bin/python -m ensurepip
    .venv/bin/python -m pip install --disable-pip-version-check --require-hashes -r requirements.txt
    cp requirements.txt .venv/.requirements-lock
  fi
fi
print 'Open http://127.0.0.1:8000 for the app, or http://127.0.0.1:8000/docs for API documentation.'
print 'Keep this window open while using the application. Press Control-C to stop.'
exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
