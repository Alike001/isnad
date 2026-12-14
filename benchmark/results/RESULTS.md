## Results: IslamicEval 2026 Subtask 2, official dev split (1358 citations)

| System | Macro | Verse text | Hadith text | Narrator | Claimed source | p50 / p95 per citation | Cost per 1,000 |
|---|---|---|---|---|---|---|---|
| Vector RAG (top-5, same rules) | **81.7%** | 86.8% | 90.5% | 86.7% | 62.9% | 8.32 / 21.48 ms | $0 |
| Hybrid RAG (vector + keyword, top-5, same rules) | **93.0%** | 98.1% | 95.1% | 96.7% | 82.3% | 13.59 / 45.15 ms | $0 |
| Graph relations off (exact match only, 0 hops) | **95.1%** | 98.6% | 95.1% | 96.7% | 90.2% | 2.48 / 22.37 ms | $0 |
| Isnad: graph walk on HydraDB (2 hops) | **93.9%** | 98.6% | 95.1% | 86.7% | 95.1% | 4.73 / 698.72 ms | $0 |

Isnad minus each baseline, macro points, 95% paired bootstrap interval:

- vs Vector RAG (top-5, same rules): [+7.6, +16.9]
- vs Hybrid RAG (vector + keyword, top-5, same rules): [-2.3, +3.3]
- vs Graph relations off (exact match only, 0 hops): [-4.2, +1.1]

HydraDB answers vs the in-memory reference graph: 0 citations differ.

### Same LLM (openai/gpt-oss-120b, temperature 0), the same 196 dev citations, stratified half Quran, half hadith

| System | Macro | Verse text | Hadith text | Narrator | Claimed source | Median latency | Avg tokens | Cost per 1,000 |
|---|---|---|---|---|---|---|---|---|
| Vector RAG top-5 + LLM | **77.7%** | 85.7% | 93.9% | 66.7% | 64.7% | 0.52 s | 768 | $0.167 |
| Isnad graph evidence + LLM | **93.7%** | 99.0% | 96.9% | 83.3% | 95.6% | 0.46 s | 335 | $0.075 |

Graph evidence minus vector-RAG evidence, macro points, 95% paired bootstrap interval: [+8.4, +25.9]

Rule arms run on a laptop CPU with no model calls, so their cost is $0. Isnad's p95 is a HydraDB round trip for the widest graph walks.

Test predictions: `benchmark/results/test_task_2_predictions.tsv` (6615 citations), for the organisers' evaluator (test gold is withheld).
