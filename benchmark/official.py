"""Official scoring. Dev: the organisers' task2_scoring.py against dev gold, run locally.
Test: predictions TSV uploaded to the organisers' evaluator (test gold is withheld).
Usage: python -m benchmark.official <arm> [dev|test|both]   arms: isnad, graph_off, vector, hybrid"""
import csv
import json
import subprocess
import sys

from isnad.corpus import ROOT, load
from isnad.data import load_labelled, load_test
from .run_eval import OUT, SETTINGS
from isnad.verify import MemoryGraph, Settings, Verifier

EVALUATOR = "RahafAwwad/IslamicEval2026-evaluator"


def verifier(arm, corpus):
    if arm == "isnad":
        from isnad.hydra import HydraGraph
        return Verifier(corpus, HydraGraph(0.25), SETTINGS)
    if arm == "graph_off":
        return Verifier(corpus, MemoryGraph(corpus, 0.25), Settings(**{**SETTINGS.__dict__, "hops": 0}))
    from .baselines import RetrievalVerifier, VectorIndex
    vi = VectorIndex(corpus); vi.warm_for(load_labelled("dev")); vi.warm_for(load_test())
    return RetrievalVerifier(corpus, vi, arm)


def write(v, cites, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["Response_ID", "Annotation_ID", "Segment_Type", "Label"])
        for c in cites:
            out = v.check(c["kind"], {k: s["text"] for k, s in c["segs"].items()})
            for t in c["segs"]:
                w.writerow([c["rid"], c["aid"], t, out[t].label if t in out else "correct"])


def main():
    arm = sys.argv[1]; which = sys.argv[2] if len(sys.argv) > 2 else "both"
    OUT.mkdir(exist_ok=True)
    corpus = load(); v = verifier(arm, corpus); res = {}
    if which in ("dev", "both"):
        p = OUT / f"dev_task_2_{arm}.tsv"; write(v, load_labelled("dev"), p)
        r = subprocess.run([sys.executable, str(ROOT / "data/raw/Scoring_scripts/task2_scoring.py"), "--pred", str(p),
                            "--ref", str(ROOT / "data/raw/dev_set/dev_task_2.tsv"), "--output", str(OUT / f"official_dev_{arm}")],
                           capture_output=True, text=True)
        sc = OUT / f"official_dev_{arm}" / "scores.json"
        res["dev_official_scorer"] = json.load(open(sc)) if sc.exists() else (r.stderr.strip()[-800:])
    if which in ("test", "both"):
        p = OUT / f"test_task_2_{arm}.tsv"; write(v, load_test(), p)
        import os
        tok = os.environ.get("HF_TOKEN")
        if tok:  # the evaluator requires a Hugging Face sign-in
            from gradio_client import Client, handle_file
            md, table = Client(EVALUATOR, hf_token=tok, verbose=False).predict(
                "Subtask 2 — Hallucination Identification", handle_file(str(p)), api_name="/evaluate")
            res["test_official_evaluator"] = {"markdown": md, "table": table}
        else:
            res["test_official_evaluator"] = f"upload {p.name} at https://huggingface.co/spaces/{EVALUATOR}"
    json.dump(res, open(OUT / f"official_{arm}.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:3000])


if __name__ == "__main__":
    main()
