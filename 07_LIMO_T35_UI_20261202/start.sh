#!/usr/bin/env bash
set -euo pipefail
limo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if ! command -v python3 >/dev/null 2>&1; then
    echo '找不到 Python 3，請先執行：sudo apt install python3'
    exit 1
fi
exec python3 "$limo_dir/start.py" "$@"
