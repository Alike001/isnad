# Isnad

**Paste a chatbot answer or a forwarded message. Isnad checks every Quran verse and hadith it quotes against the source books, and shows where each one really comes from.**

> In the official IslamicEval 2026 data, **79% of the hadith texts and 68% of the Quran verses quoted by 12 LLMs were wrong** (467 of 588 and 476 of 698 in the dev split). Muslims ask chatbots about their religion every day, and fabricated "hadith" spread on WhatsApp every day. Nobody checks the quotes.

**Try it: [getisnad.vercel.app](https://getisnad.vercel.app)**. It works on any phone, needs no login, and nothing is stored. It is hosted on Render's free plan, so if nobody has used it for a while, **the first check can take up to about a minute** while the server wakes up. After that, each check takes about a second ([details](#how-the-live-demo-is-hosted)). Open [a forwarded message](https://getisnad.vercel.app/?ex=forward) or [a chatbot answer](https://getisnad.vercel.app/?ex=chatbot) to see it work.

**Videos:** [technical walkthrough (under 5 min)](https://youtu.be/HYa4YSmEnPs) · [launch video](https://x.com/IamAlikeX/status/2132661854065315991)

**Result in one line:** on the organisers' blind IslamicEval 2026 test set (6,615 citations), Isnad scores **92.3%**, against **87.9%** for hybrid RAG and **72.8%** for vector RAG ([details](#results)).

**Industry:** trust and safety for Islamic AI and religious publishing. **The professional who uses it:** the content reviewer at an Islamic chatbot company, an imam's office, an Islamic publisher, or a hadith student checking a citation. Their documents are the Quran and the six canonical hadith books, and the question they ask all day is *"is this quote real, and is it attributed correctly?"*

Isnad (إسناد) is the chain of narrators that carries a hadith back to the Prophet ﷺ. Checking a hadith has always meant walking that chain. Isnad walks it as a graph, stored in [HydraDB](https://github.com/hydra-db/hydradb) and written through [SelfGraph](https://github.com/hydra-db/selfgraph).

## How this meets the brief

| The brief asks for | Where it is |
|---|---|
| HydraDB as the graph DB, SelfGraph turning text into the graph | 66,302 entities and 338,732 relations written through SelfGraph into HydraDB 0.5.0. The live app queries HydraDB on every check |
| A tool a professional would trust; every answer shows its path and sources | [getisnad.vercel.app](https://getisnad.vercel.app): each verdict shows narrator → hadith → every book that carries it, plus the full record and a quran.com link |
| A public benchmark with real documents, gold answers and an official test split | IslamicEval 2026 Subtask 2 (ACL shared task, CC BY 4.0), scored with the organisers' own scorer. Test predictions for their blind evaluator are in `benchmark/results/` |
| Beat vector RAG on the same text with the same LLM | [Results](#results): blind test set 92.3% vs 72.8% (same rules); same LLM 93.7% vs 77.7%, with only the evidence changing |
| Accuracy, cost and latency per question | [Results](#results) |
| `make eval` reruns every number; a benchmark harness folder | [`benchmark/`](benchmark/): the harness, cached LLM replies, results, and [what was tuned on which split](benchmark/README.md#what-was-tuned-on-which-split-no-overtuning). Deterministic, and no API key is needed |
| Who needs it, and would they pay | [Who pays](#who-pays) |
| Deployed product, open-source repo, walkthrough and launch videos | [getisnad.vercel.app](https://getisnad.vercel.app), MIT licence, [walkthrough](https://youtu.be/HYa4YSmEnPs), [launch post](https://x.com/IamAlikeX/status/2132661854065315991) |

---

## What it does, in one example

A forwarded message says:

> «اطلبوا العلم ولو بالصين» (رواه البخاري): "Seek knowledge even in China" (narrated by Bukhari)

Isnad answers:

| Check | Verdict | Why |
|---|---|---|
| Hadith wording | ✕ Not in the books | This wording is in none of the six books (Bukhari, Muslim, Abu Dawud, Tirmidhi, Nasa'i, Ibn Majah) |
| Claimed source | ? Can't confirm | The quoted wording isn't real, so the attribution can't be checked |
| Closest real hadith | shown with its book, number, chapter, chain and full text | |

For a real hadith quoted with the wrong book, or a real verse quoted with the wrong surah, it says **"Real text, wrong source"**, then gives the correct reference and a link to quran.com.

Every verdict shows **its path** (named narrator → this saying → every book that carries it) and **its sources** (the exact record, with number and chain).

## Why a graph and not a vector index

Checking whether the *words* are real is text matching. Checking whether the *attribution* is right is a question about relationships:

- *"Narrated by Bukhari and Muslim"*: is this saying in **both** books, in **any** of its wordings? The same hadith appears in several books with different wording. A vector index returns the five most similar passages. It can't tell you that the version in Muslim #6724 and the one in Bukhari #6094 are the same hadith.
- *"From Abu Hurayrah"*: is he in the chain of **any** version of this hadith?

Isnad stores the six books as a graph:

```
(Narrator)-[:NARRATED {pos}]->(Hadith)-[:IN_BOOK]->(Book)
(Narrator)-[:HEARD_FROM]->(Narrator)
(Hadith)-[:PARALLEL_OF {score}]->(Hadith)      # same saying, different book or wording
(Verse)-[:IN_SURAH]->(Surah)
```

| | |
|---|---|
| Entities | 66,302 (34,994 hadith, 24,952 narrator names, 6,236 verses, 114 surahs, 6 books) |
| Relations | 338,732 (176,713 NARRATED, 62,077 PARALLEL_OF, 58,712 HEARD_FROM, 34,994 IN_BOOK, 6,236 IN_SURAH) |
| Store | HydraDB 0.5.0, written through SelfGraph 0.3.0 (`isnad/graph_build.py`) |
| Query | Cypher over Bolt: a 2-hop walk along `PARALLEL_OF`, then `IN_BOOK` and `NARRATED` (`isnad/hydra.py`) |

The chains themselves are text turned into graph: each hadith's Arabic isnad (حدثنا فلان عن فلان …) is parsed into an ordered list of narrators. Parallels are linked by shared rare 3-word phrases (`isnad/corpus.py`).

## Results

Benchmark: **[IslamicEval 2026](https://github.com/Watheq9/IslamicEval2026), Subtask 2 (hallucination identification).** These are real answers from 12 LLMs to real user questions from the Ansari Islamic chatbot, with every quoted verse and hadith labelled by experts. Each citation is split into up to four parts: the verse text, the hadith text (matn), the narrator (isnad) and the claimed source, and each part is labelled *correct* or *incorrect*. The official metric is the macro average of per-part accuracy.

### Official test split: scored by the organisers' blind evaluator

The test answers are withheld by the IslamicEval organisers. We submitted one prediction file per arm to [their evaluator](https://rahafawwad-islamiceval2026-evaluator.hf.space), one submission each, with no resubmits (`benchmark/results/official_test.json`).

| System, 6,615 test citations | Macro | Verse text | Hadith text | Narrator | Claimed source |
|---|---|---|---|---|---|
| Vector RAG (top-5, same rules) | 72.8% | 78.0% | 80.3% | 73.1% | 59.9% |
| Hybrid RAG (vector + keyword) | 87.9% | 97.6% | 91.4% | 80.4% | 82.1% |
| Graph relations off (exact match only) | 88.9% | 98.6% | 91.0% | 78.7% | 87.2% |
| **Isnad: graph walk on HydraDB** | **92.3%** | **98.6%** | 91.0% | **84.5%** | **95.0%** |

On unseen data, Isnad beats vector RAG by **+19.5 points**, hybrid RAG by **+4.4**, and its own graph-off control by **+3.4**. The gain sits in exactly the two columns that need relations: narrator (+5.8 over graph-off) and claimed source (+7.8). For reference, the shared-task winner scored 94.52% on this test set with a supervised classifier (TF-IDF + SVM + rules) trained on the labels. Isnad has no trained classifier: it is a lookup and graph walk with five thresholds.

**Dev split and LLM headline.** With the same LLM and the same citations, giving the model Isnad's graph evidence instead of vector-RAG passages lifts accuracy from **77.7% to 93.7%** (95% interval for the gain: +8.4 to +25.9 points), with **less than half the tokens and cost**. With the same rules and no LLM, Isnad beats vector RAG by **+12.2 points** on dev (interval +7.6 to +16.9). On "is it really in the book it's attributed to?", the question the graph exists for, it scores **95.1% vs 62.9%**.

### Official dev split, scored with the organisers' method (1,358 citations; our scorer matches their `task2_scoring.py` exactly)

| System | Macro | Verse text | Hadith text | Narrator | Claimed source | p50 / p95 per citation | Cost per 1,000 |
|---|---|---|---|---|---|---|---|
| Vector RAG (top-5, same rules) | **81.7%** | 86.8% | 90.5% | 86.7% | 62.9% | 10.49 / 24.53 ms | $0 |
| Hybrid RAG (vector + keyword, top-5, same rules) | **93.0%** | 98.1% | 95.1% | 96.7% | 82.3% | 18.55 / 57.01 ms | $0 |
| Graph relations off (exact match only, 0 hops) | **95.1%** | 98.6% | 95.1% | 96.7% | 90.2% | 2.71 / 22.88 ms | $0 |
| Isnad: graph walk on HydraDB (2 hops) | **93.9%** | 98.6% | 95.1% | 86.7% | 95.1% | 4.46 / 731.9 ms | $0 |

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

**Fairness.** Every arm sees the same source text (the official six-book and Quran corpora) and applies the same decision rules and thresholds. The only difference is where the evidence comes from:

- **Vector RAG**: top-5 passages by multilingual embedding (MiniLM-L12, 384-d).
- **Hybrid RAG**: vector and keyword rankings fused (RRF).
- **Graph off**: exact matches only, with no walk along the graph.
- **Isnad**: the HydraDB graph walk.

Thresholds were tuned on the train split only. Dev was scored once with frozen settings. The test labels are withheld by the organisers. `benchmark/results/test_task_2_{isnad,graph_off,vector,hybrid}.tsv` are the files for their [official evaluator](https://huggingface.co/spaces/RahafAwwad/IslamicEval2026-evaluator) (`make official` submits them when `HF_TOKEN` is set).

**Same LLM, both ways.** A fixed, stratified sample of 196 dev citations (half Quran, half hadith) is labelled twice by `openai/gpt-oss-120b` (Groq, temperature 0). One run gets the vector-RAG top-5 passages as evidence, the other gets Isnad's graph evidence. Everything else is identical: the prompt, the model, and 4 citations per request (the free tier limits requests per day). The two arms are scored on the same citations. Each reply is cached in `benchmark/llm_cache/` together with its full prompt, so `make eval` replays them with no API key and anyone can read exactly what the model saw.

**Honest notes**

- The shared-task winner scored 94.52% on the test split with TF-IDF + SVM + rules. We report it as the state of the art. It is a different, test-split number, not our baseline.
- **Dev is small for narrators.** It has 30 narrator checks, so one item moves that column by 3.3 points. On dev, the graph-off control edges out Isnad on macro (95.1% vs 93.9%) because of 3 narrator items. On the 31× larger train split, Isnad leads every arm, and every interval excludes zero (table above). We report both rather than retuning on dev.
- Narrator checks are the weakest part: the corpus has 1,867 hadith with no parseable chain, and names vary (عبد الله alone is ambiguous). Isnad refuses to match a bare common name rather than guess.
- Isnad checks whether a quote is *in* the books. It does not grade a hadith's authenticity (sahih/da'if). That is a scholar's job.

## Who pays

| Buyer | Pain | What they buy |
|---|---|---|
| **Islamic AI apps**: Ansari, Fanar (1.9M accesses in its first year), Muslim Pro's AI, Quran/hadith apps, Islamic edtech | Their chatbots fabricate verses and hadith. In this domain one fake hadith costs user trust for good | A guardrail API between their LLM and the user, priced per check like a moderation API. Wrong quotes come back with the correct text and reference |
| **Content and fatwa teams, publishers, imams' offices** | Checking citations by hand is slow and specialist work | A web checker plus bulk checks of drafts |
| **Everyone with a family WhatsApp group** | "Forward this hadith and get reward" messages, often fabricated | The free web app: paste and check. This is the growth channel |

The research community treats this as a priority problem: an ACL shared task in 2025 and 2026, with 16 teams. In this hackathon, no other team works on religious text.

## Run it yourself

### 1. Use it online (nothing to install)

[getisnad.vercel.app](https://getisnad.vercel.app). You can link straight to an example with `?ex=forward` or `?ex=chatbot`, or to your own text with `?q=…`.

### 2. Run the whole product locally, from source

**You need:** Linux or macOS (on Windows, use WSL2), Docker, Python 3.11 or newer, `make`, about 4 GB of free RAM and 3 GB of disk. You do **not** need an API key.

```bash
git clone https://github.com/Alike001/isnad && cd isnad
make setup        # python venv + deps                                        (~3 min)
make data         # official IslamicEval 2026 data (CC BY 4.0) + parsed corpus (~2 min)
make hydradb      # one local HydraDB 0.5.0 node in docker, on 127.0.0.1:7687
make graph        # write the graph into HydraDB through SelfGraph            (~15 min)
make app          # open http://localhost:8000
```

**No Docker?** `make setup data`, then `ISNAD_GRAPH=memory make app`. This serves the same verifier from an in-memory copy of the graph, and it gives identical verdicts (see [`benchmark/parity.py`](benchmark/parity.py)).

Check it from the command line:

```bash
curl -s localhost:8000/api/health
curl -s -X POST localhost:8000/api/check -H 'content-type: application/json' \
     -d '{"text": "قال رسول الله ﷺ: «إنما الأعمال بالنيات» (رواه البخاري)"}'
```

`POST /api/check` returns every citation found, with a verdict per part (`matn`, `Ayah`, `isnad`, `claimed_source`), the reason, the graph path and the source records. This is the same call an Islamic AI app would make as a guardrail.

### 3. Reproduce every number

```bash
make eval         # dev split, all arms, CIs, cost, latency, same-LLM table → benchmark/results/RESULTS.md   (~25 min)
make eval-memory  # the same against the in-memory graph, no docker
make eval-train   # the 15,243-citation train-split check, with bootstrap intervals                        (~1 h)
make official     # the organisers' scorer on dev; test-split files for their blind evaluator
make test         # unit tests
```

The LLM rows replay from cached replies (`benchmark/llm_cache/`), so no key is needed. Details and the tuning disclosure are in [`benchmark/README.md`](benchmark/README.md).

### Settings (environment variables)

All of these are optional. The defaults work with the commands above.

| Variable | Default | What it does |
|---|---|---|
| `ISNAD_GRAPH` | `hydradb` | `memory` runs the app or eval on the in-memory graph instead of HydraDB (no docker) |
| `HYDRADB_URI` | `bolt://127.0.0.1:7687` | Where the HydraDB node listens |
| `HYDRADB_TOKEN` | read from `.hydradb/auth-token` | HydraDB auth token. `make hydradb` creates it |
| `ISNAD_NAMESPACE` | `isnad` | SelfGraph namespace the graph is written to and read from |
| `GROQ_API_KEY` | none | Only to **re-query** the LLM instead of replaying the cache (`python -m benchmark.fill_llm <arm>`) |
| `ISNAD_LLM` | `openai/gpt-oss-120b` | Model used when re-querying |
| `HF_TOKEN` | none | Only for `make official` to submit test files to the organisers' evaluator |
| `PORT` | `7860` | Port of the all-in-one container |

### 4. One container: HydraDB + app + the prebuilt graph

`make image` copies the loaded graph out of the HydraDB volume and builds one container (`deploy/Dockerfile`). It starts its own HydraDB node with a fresh random token, waits until the node is ready, then serves the app:

```bash
make image && docker run -p 7860:7860 isnad:latest     # open http://localhost:7860
```

### How the live demo is hosted

| Part | Where | Notes |
|---|---|---|
| The page | Vercel ([getisnad.vercel.app](https://getisnad.vercel.app)) | One HTML page with no framework, no build step and no login, so it works on any phone. `/api` is forwarded to the app below (`scripts/publish.sh` writes the rewrite) |
| The app + HydraDB | Render, **free plan** ([isnad-yclz.onrender.com](https://isnad-yclz.onrender.com/api/health)) | One container (`deploy/Dockerfile.render`, `render.yaml`): a HydraDB 0.5.0 node with the prebuilt graph, plus the app. The graph is downloaded at build time from the [`graph-data-v1` release](https://github.com/Alike001/isnad/releases/tag/graph-data-v1) and checked against its sha256. It uses about 350 MB of the 512 MB the free plan allows |

**What the free plan means for you:**

- Render puts a free server to sleep after **15 minutes without requests**. The next request wakes it, which takes **about 50 seconds to a minute**. After that, checks take about 1 second each (Render's free CPU is shared; on a laptop a check takes under 0.3 s).
- To avoid that wait during judging, a GitHub Actions job ([`keep-awake.yml`](.github/workflows/keep-awake.yml)) pings the demo every 10 minutes. GitHub can delay scheduled jobs, so an occasional cold start is still possible: if the first check seems slow, wait a minute and try again.
- To switch the ping off after judging: GitHub → Actions → "Keep the demo awake" → ⋯ → Disable workflow.
- Nothing you paste is stored, on any of these.

To host your own copy: fork the repo and open `https://render.com/deploy?repo=<your fork URL>` (free plan, no settings to change). Or run `deploy/Dockerfile` anywhere that runs Docker, as in [section 4](#4-one-container-hydradb--app--the-prebuilt-graph).

## Engineering notes

- **Scored by the organisers' code.** `benchmark/official.py` runs the shared task's own `task2_scoring.py` on the dev split, and our scorer agrees with it to the last digit. Test-split predictions (`benchmark/results/test_task_2_*.tsv`) are for the organisers' evaluator, because the test gold is withheld.
- **Same answer every run.** Candidate ties are broken by record id and scores are summed in a fixed order. The dev predictions hash identically under three different Python hash seeds.
- **HydraDB = reference.** The verifier gives identical verdicts from HydraDB and from an in-memory copy of the graph, on all 1,358 dev citations (`python -m benchmark.parity`).

- **SelfGraph contribution.** We reported [selfgraph#1544](https://github.com/hydra-db/selfgraph/issues/1544). A maintainer reproduced it in both SDKs and folded it into the scope of [#1476](https://github.com/hydra-db/selfgraph/issues/1476), which [PR #1555](https://github.com/hydra-db/selfgraph/pull/1555) fixes. What we found: writing 339k relations with `insert.facts` slowed to 25 edges/s, because on every write the HydraDB store scans all existing edges of each source node to clear null columns, and on hub nodes (a book with 7,000 hadith) that scan exceeds HydraDB's 30 s query limit. Writing fresh relations without null fields, with eight batches in flight to share WAL flushes, runs at 435 edges/s (`isnad/graph_build.py`). The relation ids and the stored document match SelfGraph's own encoding, so `g.relations.list(...)` reads them back normally.
- Arabic normalisation (`isnad/norm.py`) removes diacritics and unifies the letter forms alif, ya, ta marbuta and hamza.
- Citation extraction (`isnad/extract.py`) is rule-based: quotation marks ﴿﴾ «» "", claimed sources from رواه/أخرجه/متفق عليه or a bracket, the narrator from a preceding عن.

## Credits

The data is from the IslamicEval 2026 shared task ([github.com/Watheq9/IslamicEval2026](https://github.com/Watheq9/IslamicEval2026)), released under CC BY 4.0: the Quran text and the six hadith books as distributed with the shared task. The graph database is HydraDB (ELv2) and the graph layer is SelfGraph (Apache-2.0).
