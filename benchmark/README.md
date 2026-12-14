# Benchmark harness

Everything needed to reproduce every number in the main README. The product (`isnad/`) never imports this folder. This folder only measures it.

**Benchmark:** [IslamicEval 2026](https://github.com/Watheq9/IslamicEval2026), Subtask 2 (hallucination identification), CC BY 4.0. These are real answers from 12 LLMs to real user questions, with every quoted verse and hadith labelled by experts. Each citation has up to four parts, each labelled correct or incorrect: verse text (`Ayah`), hadith text (`matn`), narrator (`isnad`) and claimed source (`claimed_source`). Metric: the macro average of per-part accuracy, with gold `N/A` excluded, exactly as in the organisers' `task2_scoring.py`.

## Reproduce

```bash
make setup data          # venv, official data, parsed corpus (data/build/corpus.json)
make hydradb graph       # HydraDB 0.5.0 in docker; write the graph through SelfGraph
make eval                # → benchmark/results/RESULTS.md and results.json   (~25 min on a laptop)
make eval-memory         # the same against the in-memory reference graph (no docker)
make eval-train          # all four rule arms on the 15,243-citation train split (~1 h)
make official            # the organisers' scorer on dev; test-split files for their evaluator
python -m benchmark.parity   # HydraDB vs in-memory graph: identical verdicts on every dev citation
```

No API key is needed. The LLM rows replay from `llm_cache/`. Each cached line holds the model, the full prompt, the citation ids and the raw reply. To re-query the model instead, delete the cache and set `GROQ_API_KEY` (`python -m benchmark.fill_llm llm_isnad_graph`, then `llm_vector_rag`).

## Files

| File | What it does |
|---|---|
| `run_eval.py` | `make eval`. Scores the four rule arms on dev (accuracy, p50/p95 latency, cost), paired bootstrap intervals, the HydraDB-vs-memory check, test predictions, and the same-LLM arms |
| `baselines.py` | The RAG baselines: vector (multilingual MiniLM-L12, 384-d, top-5) and hybrid (vector + keyword, reciprocal-rank fusion). They use **the same decision rules and thresholds** as Isnad; only the evidence source differs |
| `llm_arms.py`, `fill_llm.py` | Same-LLM comparison: `openai/gpt-oss-120b` on Groq, temperature 0, the same prompt, 4 citations per request, given either vector-RAG passages or Isnad's graph evidence |
| `official.py` | Runs the organisers' `task2_scoring.py` on dev, writes `results/test_task_2_<arm>.tsv` for their [blind evaluator](https://rahafawwad-islamiceval2026-evaluator.hf.space), and submits them if `HF_TOKEN` is set |
| `train_eval.py` | All rule arms on the train split, with intervals |
| `parity.py` | Verdicts from HydraDB vs from the in-memory copy of the same graph |
| `evaluate.py` | Per-part accuracy and macro, matching the official scorer |

## What was tuned, on which split (no overtuning)

The organisers will disqualify overtuning, so here is exactly what we did:

- **Test split:** never used for anything. Its gold labels are withheld by the organisers, so we cannot see them. We only write prediction files for their evaluator.
- **Train split (15,243 citations): all tuning.** We chose these settings on train: the parallel-link threshold (`min_score` 0.25), walk depth (`hops` 2), how many closest records attribution uses (`near_k` 3), and the near-verbatim threshold (`fuzzy` 0.9, at least 6 words). The narrator-name rules were built from train errors and hand-written examples.
- **Dev split (1,358 citations): reporting.** We looked at dev during development at these points, and we disclose them:
  1. The first end-to-end run, to check the pipeline worked.
  2. One check run on train and dev together after the name-matching fix. That fix was motivated by a product example, where a bare "عبد الله" matched "عبد الله بن عمر".
  3. The final runs with frozen settings.

  No setting was chosen by its dev score. When dev showed the graph-off control slightly ahead (3 narrator items out of 30), we did **not** retune. We ran the larger train-split check instead and report both.
- **Baselines get the same settings.** Vector and hybrid RAG use the same thresholds and rules. Nothing was tuned per arm.
- **LLM arms:** the prompt was written once and is identical for both arms. An earlier run with `gpt-oss-20b` covered only the graph arm (96 citations) before Groq's free daily limit (100 requests per model) ran out, so it has no RAG counterpart and is not compared. It is kept in `llm_cache/old-gpt-oss-20b-unbatched.jsonl` for transparency.
- **Determinism:** ties are broken by record id and sums use a fixed order, so the dev predictions hash identically under different Python hash seeds. `make eval` gives the same numbers every run.
