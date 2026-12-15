#!/usr/bin/env bash
# Keep getisnad.vercel.app pointed at the current Cloudflare quick tunnel.
# Republish whenever the tunnel URL changes. If the tunnel stops answering for ~2 minutes
# while the local app is healthy (quick tunnels can be expired by Cloudflare), restart it to get a new URL.
cd "$(dirname "$0")/.."
last=""; bad=0
while true; do
  url=$(grep -o "https://[a-z0-9-]*\.trycloudflare\.com" data/build/tunnel.log 2>/dev/null | tail -1)
  if [ -n "$url" ] && curl -fsS -m 15 "$url/api/health" >/dev/null 2>&1; then
    bad=0
    if [ "$url" != "$last" ]; then
      echo "$(date -u +%FT%TZ) publishing $url"
      scripts/publish.sh "$url" && last=$url
    fi
  elif curl -fsS -m 5 http://localhost:8765/api/health >/dev/null 2>&1; then
    bad=$((bad + 1))
    if [ "$bad" -ge 4 ]; then
      echo "$(date -u +%FT%TZ) tunnel $url not answering; restarting it"
      systemctl --user restart isnad-cf; bad=0; sleep 20
    fi
  fi
  sleep 30
done
