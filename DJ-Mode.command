#!/bin/bash
cd "$(dirname "$0")"
PY="$HOME/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
pkill -f "djmode/server.py" 2>/dev/null
sleep 0.5
echo "DJ Mode basliyor -> http://127.0.0.1:8899"
echo "Kapatmak icin bu pencereyi kapat veya Ctrl+C."
"$PY" djmode/server.py
