"""`make eval`: rerun every number in the README.

1. Rule arms on the full official dev split (gold labels local): vector RAG, hybrid RAG, graph off, Isnad (HydraDB).
2. Official test predictions (Subtask 2 TSV) for the organisers' blind evaluator.
3. Same-LLM arms on a fixed stratified dev sample (replayed from benchmark/llm_cache without a key).
Writes benchmark/results/results.json and benchmark/results/RESULTS.md.
"""
from __future__ import annotations

import collections
import csv
import json
import os
import random
import statistics
import sys
import time

from isnad.corpus import ROOT, load
from isnad.data import load_labelled, load_test
from .evaluate import TYPES, score
from isnad.verify import MemoryGraph, Settings, Verifier

OUT = ROOT / "benchmark" / "results"
SETTINGS = Settings(hops=2, near_k=3, fuzzy=0.9, fuzzy_min_words=6)


def timed_score(name, verifier, cites):
    lat = []

    class T:
        def check(self, kind, segs):
            t = time.perf_counter()
            r = verifier.check(kind, segs)
            lat.append((time.perf_counter() - t) * 1000)
            return r

    per, _ = score(T(), cites)
    per["arm"] = name
    per["ms_p50"] = round(statistics.median(lat), 2)
    per["ms_p95"] = round(sorted(lat)[int(0.95 * len(lat))], 2)
    per["usd_per_1000"] = 0.0
    return per


def bootstrap_diff(a_correct, b_correct, n=2000, seed=7):
    """95% interval for macro difference via paired resampling of citations."""
    rng = random.Random(seed)
    keys = list(a_correct)
    diffs = []
    for _ in range(n):
        smp = [keys[rng.randrange(len(keys))] for _ in keys]
        def macro(d):
            acc = collections.defaultdict(list)
            for k in smp:
                for t, v in d[k].items():
                    acc[t].append(v)
            return sum(sum(v) / len(v) for v in acc.values()) / len(acc)
        diffs.append(macro(a_correct) - macro(b_correct))
    diffs.sort()
    return round(diffs[int(0.025 * n)] * 100, 1), round(diffs[int(0.975 * n)] * 100, 1)


def per_cite(verifier, cites):
    out = {}
    for c in cites:
        v = verifier.check(c["kind"], {k: s["text"] for k, s in c["segs"].items()})
        out[(c["rid"], c["aid"])] = {t: int((v[t].label if t in v else "correct") == s["label"])
                                     for t, s in c["segs"].items() if s["label"] in ("correct", "incorrect")}
    return {k: v for k, v in out.items() if v}


def write_test_predictions(verifier, path):
    test = load_test()
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["Response_ID", "Annotation_ID", "Segment_Type", "Label"])
        for c in test:
            v = verifier.check(c["kind"], {k: s["text"] for k, s in c["segs"].items()})
            for t in c["segs"]:
                w.writerow([c["rid"], c["aid"], t, v[t].label if t in v else "correct"])
    return len(test)


def llm_arms(corpus, isnad_verifier, rag_verifier, dev):
    """Same LLM, two kinds of evidence. Scored on the citations both arms answered (paired)."""
    from . import llm_arms as L

    smp = L.sample(dev)
    arms = (("llm_vector_rag", "Vector RAG top-5 + LLM", lambda c: L.rag_evidence(rag_verifier, c)),
            ("llm_isnad_graph", "Isnad graph evidence + LLM", lambda c: L.graph_evidence(isnad_verifier, c)))
    timed = {}
    for arm, _, ev in arms:
        lat = {}
        def ev_t(c, ev=ev, lat=lat):
            t = time.perf_counter(); e = ev(c); lat[(c["rid"], c["aid"])] = time.perf_counter() - t; return e
        timed[arm] = (L.run_arm(arm, smp, ev_t), lat)
    both = [c for c in smp if all((c["rid"], c["aid"]) in timed[a][0] for a, _, _ in arms)]
    rows, correct = {}, {}
    for arm, name, _ in arms:
        replies, lat = timed[arm]
        acc = collections.Counter(); tot = collections.Counter(); cost = 0.0; secs = []; toks = []; pc = {}
        for c in both:
            k = (c["rid"], c["aid"]); r = replies[k]
            cost += L.cost(r); secs.append(r["secs"] + lat.get(k, 0)); toks.append(r["in"] + r["out"])
            lab = {str(x).lower(): str(v).lower() for x, v in r["labels"].items()}
            pc[k] = {}
            for t, sg in c["segs"].items():
                if sg["label"] not in ("correct", "incorrect"):
                    continue
                # the model sometimes names verse text "matn"; a missing answer counts against the arm
                pred = lab.get(t.lower()) or (lab.get("matn") if t == "Ayah" else None) or "missing"
                ok = int(pred == sg["label"]); tot[t] += 1; acc[t] += ok; pc[k][t] = ok
        per = {t: acc[t] / tot[t] for t in TYPES if tot[t]}
        per["macro"] = sum(per.values()) / len(per)
        per.update({"arm": name, "model": L.MODEL, "n": dict(tot), "citations": len(both),
                    "usd_per_1000": round(cost / max(len(both), 1) * 1000, 3),
                    "s_p50": statistics.median(secs) if secs else 0, "tokens_avg": round(sum(toks) / max(len(toks), 1))})
        rows[arm] = per; correct[arm] = {k: v for k, v in pc.items() if v}
    if both:
        rows["graph_minus_rag_ci"] = bootstrap_diff(correct["llm_isnad_graph"], correct["llm_vector_rag"])
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    corpus = load()
    dev = load_labelled("dev")
    results = {"split": "IslamicEval 2026 Subtask 2, official dev split", "citations": len(dev), "arms": []}

    from .baselines import RetrievalVerifier, VectorIndex

    vindex = VectorIndex(corpus)
    vindex.warm_for(dev)
    vec = RetrievalVerifier(corpus, vindex, "vector")
    hyb = RetrievalVerifier(corpus, vindex, "hybrid")
    use_memory = os.environ.get("ISNAD_GRAPH") == "memory"
    if use_memory:
        graph = MemoryGraph(corpus, 0.25)
    else:
        from isnad.hydra import HydraGraph
        graph = HydraGraph(0.25)
    isnad = Verifier(corpus, graph, SETTINGS)
    off = Verifier(corpus, MemoryGraph(corpus, 0.25), Settings(**{**SETTINGS.__dict__, "hops": 0}))

    arms = [("Vector RAG (top-5, same rules)", vec), ("Hybrid RAG (vector + keyword, top-5, same rules)", hyb),
            ("Graph relations off (exact match only, 0 hops)", off),
            (f"Isnad: graph walk on {'memory' if use_memory else 'HydraDB'} (2 hops)", isnad)]
    for name, v in arms:
        print("scoring", name, flush=True)
        results["arms"].append(timed_score(name, v, dev))
    pc = {name: per_cite(v, dev) for name, v in arms}
    names = [a[0] for a in arms]
    results["isnad_vs"] = {n: bootstrap_diff(pc[names[-1]], pc[n]) for n in names[:-1]}

    if not use_memory:
        mem = Verifier(corpus, MemoryGraph(corpus, 0.25), SETTINGS)
        diff = sum(1 for c in dev if {k: x.label for k, x in mem.check(c["kind"], {t: s["text"] for t, s in c["segs"].items()}).items()}
                   != {k: x.label for k, x in isnad.check(c["kind"], {t: s["text"] for t, s in c["segs"].items()}).items()})
        results["hydradb_vs_memory_disagreements"] = diff

    results["test_predictions"] = {"file": "benchmark/results/test_task_2_predictions.tsv",
                                   "citations": write_test_predictions(isnad, OUT / "test_task_2_predictions.tsv"),
                                   "score": "submit to the official evaluator: https://huggingface.co/spaces/RahafAwwad/IslamicEval2026-evaluator"}
    try:
        results["llm"] = llm_arms(corpus, isnad, vec, dev)
    except RuntimeError as e:
        results["llm"] = {"skipped": str(e)}
    json.dump(results, open(OUT / "results.json", "w"), indent=1, ensure_ascii=False)
    (OUT / "RESULTS.md").write_text(render(results))
    print(render(results))


def render(r):
    pct = lambda x: f"{x*100:.1f}%"
    lines = [f"## Results: {r['split']} ({r['citations']} citations)", "",
             "| System | Macro | Verse text | Hadith text | Narrator | Claimed source | p50 / p95 per citation | Cost per 1,000 |",
             "|---|---|---|---|---|---|---|---|"]
    for a in r["arms"]:
        lines.append(f"| {a['arm']} | **{pct(a['macro'])}** | {pct(a['Ayah'])} | {pct(a['matn'])} | {pct(a['isnad'])} | {pct(a['claimed_source'])} | {a['ms_p50']} / {a['ms_p95']} ms | $0 |")
    lines += ["", "Isnad minus each baseline, macro points, 95% paired bootstrap interval:", ""]
    for n, (lo, hi) in r["isnad_vs"].items():
        lines.append(f"- vs {n}: [{lo:+}, {hi:+}]")
    if "hydradb_vs_memory_disagreements" in r:
        lines.append(f"\nHydraDB answers vs the in-memory reference graph: {r['hydradb_vs_memory_disagreements']} citations differ.")
    llm = {k: v for k, v in r.get("llm", {}).items() if isinstance(v, dict)}
    if llm:
        first = next(iter(llm.values()))
        n = first["citations"]
        lines += ["", f"### Same LLM ({first['model']}, temperature 0), the same {n} dev citations, stratified half Quran, half hadith", "",
                  "| System | Macro | Verse text | Hadith text | Narrator | Claimed source | Median latency | Avg tokens | Cost per 1,000 |", "|---|---|---|---|---|---|---|---|---|"]
        for a in llm.values():
            g = lambda k: pct(a[k]) if k in a else "n/a"
            lines.append(f"| {a['arm']} | **{pct(a['macro'])}** | {g('Ayah')} | {g('matn')} | {g('isnad')} | {g('claimed_source')} | {a['s_p50']:.2f} s | {a['tokens_avg']} | ${a['usd_per_1000']} |")
        if "graph_minus_rag_ci" in r["llm"]:
            lo, hi = r["llm"]["graph_minus_rag_ci"]
            lines.append(f"\nGraph evidence minus vector-RAG evidence, macro points, 95% paired bootstrap interval: [{lo:+}, {hi:+}]")
    lines += ["", f"Rule arms run on a laptop CPU with no model calls, so their cost is $0. Isnad's p95 is a HydraDB round trip for the widest graph walks.",
              "", f"Test predictions: `{r['test_predictions']['file']}` ({r['test_predictions']['citations']} citations), for the organisers' evaluator (test gold is withheld)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
