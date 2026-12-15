#!/usr/bin/env bash
# Start HydraDB on loopback, wait until it is ready, then serve the app on $PORT.
set -euo pipefail
export HYDRADB_TOKEN=${HYDRADB_TOKEN:-$(head -c 64 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 40)}
printf '%s' "$HYDRADB_TOKEN" > /tmp/auth-token
CLOUD_PROVIDER=local LOCAL_PATH=/data GRAPH_NAMESPACE=default GRAPH_ID=default GRAPH_CELL_ID=cell-0 GRAPH_CELLS=cell-0 \
GRAPH_NODE_ID=node-0 GRAPH_BOLT_ADDR=127.0.0.1:7687 GRAPH_HTTP_ADDR=127.0.0.1:8443 GRAPH_ADMIN_ADDR=127.0.0.1:9090 \
GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
GRAPH_AUTH_TOKEN_FILE=/tmp/auth-token GRAPH_ALLOW_PLAINTEXT=true RUST_LOG=warn \
  /usr/local/bin/graph-node &
for i in $(seq 1 180); do curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1 && break; sleep 1; done
curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1 || { echo "HydraDB did not become ready" >&2; exit 1; }
exec /venv/bin/uvicorn isnad.app:app --host 0.0.0.0 --port "${PORT:-7860}"
