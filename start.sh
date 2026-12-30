#!/bin/sh
# Launch from the project folder on macOS or Linux.
set -eu
cd "$(dirname "$0")"

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    echo "Install Python 3.10 or newer, then try again." >&2
    exit 1
fi

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
python=.venv/bin/python
# Python from python.org can lack trusted certificates on macOS, which blocks Telegram.
if [ -z "${SSL_CERT_FILE-}" ] && [ -f /etc/ssl/cert.pem ] && "$python" -c '
import ssl, sys
paths = ssl.get_default_verify_paths()
sys.exit(bool(paths.cafile or paths.capath))'; then
    export SSL_CERT_FILE=/etc/ssl/cert.pem
fi
if [ ! -f .venv/.ready ] || [ requirements.txt -nt .venv/.ready ]; then
    "$python" -m pip install -r requirements.txt
    if [ "${1-}" = env ]; then
        exec "$python" watch.py "$@"
    fi
    if ! command -v chromium >/dev/null 2>&1; then
        "$python" -m playwright install chromium
    fi
    touch .venv/.ready
fi

if [ "$#" -gt 0 ]; then
    exec "$python" watch.py "$@"
fi

if [ ! -f "$HOME/.ins-grade-watch/access.json" ] || [ ! -f "$HOME/.ins-grade-watch/state.json" ]; then
    "$python" watch.py setup
fi
exec "$python" watch.py run
