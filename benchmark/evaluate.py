"""Score a verifier on a labelled split with the official per-segment-type macro accuracy."""
from __future__ import annotations
import collections, time

TYPES = ["Ayah", "matn", "isnad", "claimed_source"]

def score(verifier, cites, limit=None):
    acc = collections.Counter(); tot = collections.Counter(); errs = collections.defaultdict(list)
    t = time.time()
    for c in cites[:limit]:
        segs = {k: v["text"] for k, v in c["segs"].items()}
        v = verifier.check(c["kind"], segs)
        for typ, s in c["segs"].items():
            if s["label"] not in ("correct", "incorrect"):
                continue
            pred = v.get(typ).label if typ in v else "correct"
            tot[typ] += 1
            if pred == s["label"]:
                acc[typ] += 1
            else:
                errs[typ].append((c, typ, pred, v.get(typ)))
    per = {t_: acc[t_] / tot[t_] for t_ in TYPES if tot[t_]}
    per["macro"] = sum(per[t_] for t_ in TYPES if t_ in per) / len([t_ for t_ in TYPES if t_ in per])
    per["n"] = dict(tot); per["secs"] = round(time.time() - t, 1)
    return per, errs
