"""HydraDB graph vs in-memory reference graph: the verifier must give identical verdicts on every dev citation."""
import time

from isnad.corpus import load
from isnad.data import load_labelled
from isnad.hydra import HydraGraph
from .run_eval import SETTINGS
from isnad.verify import MemoryGraph, Verifier

c = load(); dev = load_labelled("dev")
m = Verifier(c, MemoryGraph(c, 0.25), SETTINGS); hg = HydraGraph(0.25); h = Verifier(c, hg, SETTINGS)
diff = []; t = time.time()
for i, x in enumerate(dev):
    segs = {k: s["text"] for k, s in x["segs"].items()}
    a = {k: v.label for k, v in m.check(x["kind"], segs).items()}
    b = {k: v.label for k, v in h.check(x["kind"], segs).items()}
    if a != b:
        diff.append((x["rid"], x["aid"], a, b))
    if i % 200 == 0:
        print(i, len(diff), round(time.time() - t), flush=True)
print("citations", len(dev), "disagreements", len(diff), "secs", round(time.time() - t), "hydra queries", hg.queries)
for d in diff[:10]:
    print(d)
print("parity done")
