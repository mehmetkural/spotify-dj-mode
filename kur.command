#!/bin/bash
set -e
cd "$(dirname "$0")"
PY="$HOME/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"

echo "==============================================="
echo " Turkolar 2026 - BPM'e gore DJ seti"
echo "==============================================="

if [ ! -f .env ]; then
  echo
  echo "Spotify uygulaman yoksa (1 dakika):"
  echo "  https://developer.spotify.com/dashboard"
  echo "  -> Create app -> Redirect URI: http://127.0.0.1:8888/callback"
  echo "  -> Settings -> Client ID ve Secret'i asagiya yapistir"
  echo
  open "https://developer.spotify.com/dashboard" 2>/dev/null || true
  read -r -p "Client ID: " CID
  read -r -s -p "Client Secret: " SEC; echo
  printf 'SPOTIFY_CLIENT_ID=%s\nSPOTIFY_CLIENT_SECRET=%s\nSPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback\n' "$CID" "$SEC" > .env
  chmod 600 .env
  echo "Kaydedildi: .env"
fi

"$PY" run_full.py --write
echo
echo "Bitti. Bu pencereyi kapatabilirsin."
read -r -p "" _ 2>/dev/null || true
