### Larger sample: the train split (15,243 labelled citations, 938 narrator checks)

Dev has only 30 narrator checks, so a single item moves that column by 3 points. The train split is 11× larger. Thresholds were tuned on train, but every arm uses the same thresholds, so this checks the *ranking* on a larger sample. It is not a held-out score. Rerun with `make eval-train`.

| System | Macro | Verse text | Hadith text | Narrator | Claimed source |
|---|---|---|---|---|---|
| Vector RAG (top-5, same rules) | 71.5% | 75.5% | 79.8% | 72.3% | 58.4% |
| Hybrid RAG (vector + keyword) | 88.5% | 98.0% | 91.3% | 82.3% | 82.4% |
| Graph relations off (0 hops) | 89.5% | 98.4% | 91.2% | 81.8% | 86.8% |
| **Isnad: graph walk (2 hops)** | 92.3% | 98.4% | 91.2% | 84.4% | 95.4% |

Isnad minus each arm, macro points, 95% paired bootstrap interval (none includes zero):

- vs Vector RAG (top-5, same rules): **[+20.0, +21.7]**
- vs Hybrid RAG (vector + keyword): **[+3.4, +4.3]**
- vs Graph relations off (0 hops): **[+2.3, +3.3]**
