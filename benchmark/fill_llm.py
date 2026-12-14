"""Fill the LLM reply cache for one arm (needs GROQ_API_KEY). `make eval` then replays it with no key."""
import sys

from isnad.corpus import load
from isnad.data import load_labelled
from . import llm_arms as L
from .run_eval import SETTINGS
from isnad.verify import MemoryGraph, Verifier

arm = sys.argv[1]
c = load()
smp = L.sample(load_labelled("dev"))
if arm == "llm_isnad_graph":
    from isnad.hydra import HydraGraph
    v = Verifier(c, HydraGraph(0.25), SETTINGS)  # exactly the verifier make eval uses, so replays hit the cache
    ev = lambda x: L.graph_evidence(v, x)
else:
    from .baselines import RetrievalVerifier, VectorIndex
    rv = RetrievalVerifier(c, VectorIndex(c), "vector")
    ev = lambda x: L.rag_evidence(rv, x)
L.run_arm(arm, smp, ev, progress=True)
print("done")
