#!/usr/bin/env bash
# Publish the page on Vercel as "isnad"; /api is forwarded to the HydraDB-backed app behind the Cloudflare tunnel.
set -euo pipefail
cd "$(dirname "$0")/.."
api=${1:-$(grep -o "https://[a-z0-9-]*\.trycloudflare\.com" data/build/tunnel.log | head -1)}
[ -n "$api" ] || { echo "no tunnel URL"; exit 1; }
out=deploy/vercel; rm -rf "$out"; mkdir -p "$out/static"
cp web/index.html "$out/index.html"; cp web/app.js web/app.css "$out/static/"
cat > "$out/vercel.json" <<JSON
{
  "rewrites": [{ "source": "/api/:path*", "destination": "$api/api/:path*" }],
  "headers": [{ "source": "/static/(.*)", "headers": [{ "key": "Cache-Control", "value": "public, max-age=300" }] }]
}
JSON
cd "$out" && npx -y vercel@latest deploy --prod --yes --name isnad 2>&1 | tail -4
