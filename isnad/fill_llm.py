"""Fill the LLM reply cache for one arm (needs GROQ_API_KEY). `make eval` then replays it with no key."""
import sys

from .corpus import load
from .data import load_labelled
from . import llm_arms as L
from .run_eval import SETTINGS
from .verify import MemoryGraph, Verifier

arm = sys.argv[1]
c = load()
smp = L.sample(load_labelled("dev"), 100)
if arm == "llm_isnad_graph":
    v = Verifier(c, MemoryGraph(c, 0.25), SETTINGS)
    ev = lambda x: L.graph_evidence(v, x)
else:
    from .baselines import RetrievalVerifier, VectorIndex
    rv = RetrievalVerifier(c, VectorIndex(c), "vector")
    ev = lambda x: L.rag_evidence(rv, x)
for i, x in enumerate(smp):
    L.ask(arm, x, ev(x))
    print(i + 1, flush=True)
print("done")
