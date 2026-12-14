# One container: HydraDB node + Isnad app, with the prebuilt graph baked in.
# Build from the repo root after `make graph`:  make image
FROM ghcr.io/hydra-db/hydradb:0.5.0
USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY deploy/requirements-app.txt .
RUN python3 -m venv /venv && /venv/bin/pip install --no-cache-dir -r requirements-app.txt
COPY isnad/ isnad/
COPY web/ web/
COPY data/build/corpus.json data/build/corpus.json
COPY deploy/graph-data/ /data/
COPY deploy/start.sh /start.sh
RUN chown -R 10001:10001 /data /app && chmod +x /start.sh
USER 10001
ENV PORT=7860 ISNAD_GRAPH=hydradb
EXPOSE 7860
ENTRYPOINT ["/start.sh"]
