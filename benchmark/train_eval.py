"""All rule arms on the train split (15,243 labelled citations, 11x dev). Thresholds were tuned on train for every arm alike,
so read these as a larger-sample check of the dev ranking, not as held-out numbers."""
import json

from .baselines import RetrievalVerifier, VectorIndex
from isnad.corpus import load
from isnad.data import load_labelled
from .evaluate import score
from .run_eval import OUT, SETTINGS, bootstrap_diff, per_cite
from isnad.verify import MemoryGraph, Settings, Verifier

c = load(); tr = load_labelled("train"); vi = VectorIndex(c); g = MemoryGraph(c, 0.25)
vi.warm_for(tr); print("queries embedded", flush=True)
arms = {"vector": RetrievalVerifier(c, vi, "vector"), "hybrid": RetrievalVerifier(c, vi, "hybrid"),
        "graph_off": Verifier(c, g, Settings(**{**SETTINGS.__dict__, "hops": 0})), "isnad": Verifier(c, g, SETTINGS)}
res = {}; pcs = {}
for name, v in arms.items():
    p, _ = score(v, tr); res[name] = {k: p[k] for k in ("Ayah", "matn", "isnad", "claimed_source", "macro")}
    pcs[name] = per_cite(v, tr); print(name, res[name], flush=True)
res["isnad_minus"] = {n: bootstrap_diff(pcs["isnad"], pcs[n], n=500) for n in ("vector", "hybrid", "graph_off")}
json.dump(res, open(OUT / "train_split.json", "w"), indent=1)
print(res["isnad_minus"]); print("TRAINDONE")
