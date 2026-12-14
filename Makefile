# Isnad: every number in the README comes from `make eval`.
PY ?= .venv/bin/python
DATA = https://raw.githubusercontent.com/Watheq9/IslamicEval2026/HEAD
FILES = Corpora/quranic_verses.json Corpora/six_hadith_books.json dev_set/dev.jsonl dev_set/dev_task_2.tsv \
        train_set/train.jsonl test_set/test_task_2.tsv test_set/reference.jsonl Scoring_scripts/task2_scoring.py

.PHONY: setup data hydradb graph eval eval-memory eval-train official app test snapshot image clean

setup:            ## python env
	python3 -m venv .venv && $(PY) -m pip install -q -r requirements.txt

data:             ## official IslamicEval 2026 data (CC BY 4.0)
	@for f in $(FILES); do mkdir -p data/raw/$$(dirname $$f); [ -s data/raw/$$f ] || curl -fsSL -o data/raw/$$f $(DATA)/$$f; done
	$(PY) -m isnad.corpus

hydradb:          ## start a local HydraDB 0.5.0 node (docker)
	./scripts/hydradb.sh

graph: data       ## write the hadith/Quran graph into HydraDB through SelfGraph
	$(PY) -m isnad.graph_build

eval: data        ## every README number, against HydraDB (LLM rows replay from benchmark/llm_cache, no key needed)
	$(PY) -m benchmark.run_eval

eval-memory: data ## same, with the in-memory reference graph (no docker)
	ISNAD_GRAPH=memory $(PY) -m benchmark.run_eval

test:
	$(PY) -m pytest -q tests

app:              ## the web app on http://localhost:8000
	$(PY) -m uvicorn isnad.app:app --host 0.0.0.0 --port 8000

snapshot:         ## copy the loaded HydraDB store out of the docker volume for the image
	rm -rf deploy/graph-data && mkdir -p deploy/graph-data
	docker run --rm -v isnad-hydradb:/data:ro -v $(PWD)/deploy/graph-data:/out --entrypoint "" --user 0 \
	  ghcr.io/hydra-db/hydradb:0.5.0 sh -c 'cp -a /data/. /out/ && chown -R $(shell id -u):$(shell id -g) /out'

image: snapshot   ## one container: HydraDB + app + prebuilt graph, serves on :7860
	docker build -f deploy/Dockerfile -t isnad:latest .

eval-train: data  ## all four arms on the 15,243-citation train split, with paired bootstrap intervals (~1 h on a laptop)
	$(PY) -m benchmark.train_eval

official: data    ## organisers' task2 scorer on dev + test prediction files for every arm (HF_TOKEN submits them)
	for a in isnad graph_off vector hybrid; do $(PY) -m benchmark.official $$a both; done
