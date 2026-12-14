#!/usr/bin/env bash
# Keep getisnad.vercel.app pointed at the current Cloudflare tunnel: republish whenever the tunnel URL changes.
cd "$(dirname "$0")/.."
last=""
while true; do
  url=$(grep -o "https://[a-z0-9-]*\.trycloudflare\.com" data/build/tunnel.log 2>/dev/null | tail -1)
  if [ -n "$url" ] && [ "$url" != "$last" ] && curl -fsS -m 15 "$url/api/health" >/dev/null 2>&1; then
    echo "$(date -u +%FT%TZ) publishing $url"
    scripts/publish.sh "$url" && last=$url
  fi
  sleep 30
done
