#!/usr/bin/env bash
# Start a single local HydraDB 0.5.0 node for development (plaintext, loopback only).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .hydradb
[ -s .hydradb/auth-token ] || head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 32 > .hydradb/auth-token
chmod 644 .hydradb/auth-token
docker volume create isnad-hydradb >/dev/null
# the node runs as uid 10001; give it the volume
docker run --rm -v isnad-hydradb:/data --entrypoint "" --user 0 ghcr.io/hydra-db/hydradb:0.5.0 chown -R 10001:10001 /data
docker rm -f isnad-hydradb >/dev/null 2>&1 || true
docker run -d --name isnad-hydradb --restart unless-stopped \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v isnad-hydradb:/data -v "$PWD/.hydradb/auth-token:/run/secrets/auth-token:ro" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  ghcr.io/hydra-db/hydradb:0.5.0 >/dev/null
for i in $(seq 1 60); do curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1 && { echo "HydraDB ready"; exit 0; }; sleep 2; done
echo "HydraDB did not become ready"; docker logs --tail 20 isnad-hydradb; exit 1
