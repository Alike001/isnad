# Isnad

**Paste a chatbot answer or a forwarded message. Isnad checks every Quran verse and hadith it quotes against the source books, and shows where each one really comes from.**

> In the official IslamicEval 2026 data, **79% of the hadith texts and 68% of the Quran verses quoted by 12 LLMs were wrong** (467 of 588 and 476 of 698 in the dev split). Muslims ask chatbots about their religion every day, and fabricated "hadith" spread on WhatsApp every day. Nobody checks the quotes.

**Try it: [getisnad.vercel.app](https://getisnad.vercel.app)**. It works on any phone, needs no login, and nothing is stored. Open [a forwarded message](https://getisnad.vercel.app/?ex=forward) or [a chatbot answer](https://getisnad.vercel.app/?ex=chatbot) to see it work.

**Industry:** trust and safety for Islamic AI and religious publishing. **The professional who uses it:** the content reviewer at an Islamic chatbot company, an imam's office, an Islamic publisher, or a hadith student checking a citation. Their documents are the Quran and the six canonical hadith books, and the question they ask all day is *"is this quote real, and is it attributed correctly?"*

Isnad (إسناد) is the chain of narrators that carries a hadith back to the Prophet ﷺ. Checking a hadith has always meant walking that chain. Isnad walks it as a graph, stored in [HydraDB](https://github.com/hydra-db/hydradb) and written through [SelfGraph](https://github.com/hydra-db/selfgraph).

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

RESULTS_TABLE

**Fairness.** Every arm sees the same source text (the official six-book and Quran corpora) and applies the same decision rules and thresholds. The only difference is where the evidence comes from:

- **Vector RAG**: top-5 passages by multilingual embedding (MiniLM-L12, 384-d).
- **Hybrid RAG**: vector and keyword rankings fused (RRF).
- **Graph off**: exact matches only, with no walk along the graph.
- **Isnad**: the HydraDB graph walk.

Thresholds were tuned on the train split only. Dev was scored once with frozen settings. The test labels are withheld by the organisers: `results/test_task_2_predictions.tsv` is the file for their [official evaluator](https://huggingface.co/spaces/RahafAwwad/IslamicEval2026-evaluator).

**Same LLM, both ways.** A fixed sample of dev citations is labelled by `gpt-oss-20b` (Groq) twice. One run gets vector-RAG passages as evidence, the other gets Isnad's graph evidence. Replies are cached in `data/llm_cache/`, so `make eval` replays them with no API key.

**Honest notes**

- The shared-task winner scored 94.52% on the test split with TF-IDF + SVM + rules. We report it as the state of the art. It is a different, test-split number, not our baseline.
- Narrator checks are the weakest part: the corpus has 1,867 hadith with no parseable chain, and names vary (عبد الله alone is ambiguous). Isnad refuses to match a bare common name rather than guess.
- Isnad checks whether a quote is *in* the books. It does not grade a hadith's authenticity (sahih/da'if). That is a scholar's job.

## Who pays

| Buyer | Pain | What they buy |
|---|---|---|
| **Islamic AI apps**: Ansari, Fanar (1.9M accesses in its first year), Muslim Pro's AI, Quran/hadith apps, Islamic edtech | Their chatbots fabricate verses and hadith. In this domain one fake hadith costs user trust for good | A guardrail API between their LLM and the user, priced per check like a moderation API. Wrong quotes come back with the correct text and reference |
| **Content and fatwa teams, publishers, imams' offices** | Checking citations by hand is slow and specialist work | A web checker plus bulk checks of drafts |
| **Everyone with a family WhatsApp group** | "Forward this hadith and get reward" messages, often fabricated | The free web app: paste and check. This is the growth channel |

The research community treats this as a priority problem: an ACL shared task in 2025 and 2026, with 16 teams. In this hackathon, no other team works on religious text.

## Run it

```bash
make setup        # python venv + deps
make data         # official IslamicEval 2026 data (CC BY 4.0) + parsed corpus
make hydradb      # local HydraDB 0.5.0 node in docker
make graph        # write the graph into HydraDB through SelfGraph (~15 min)
make eval         # every number above → results/RESULTS.md, results/results.json
make app          # http://localhost:8000
```

`make eval-memory` reruns everything against the in-memory reference graph without docker. `make eval` also counts the citations where HydraDB and the in-memory graph disagree; the expected count is 0.

The web app is one HTML page with no framework, no build step and no login. It works on any phone. You can link to an example with `?ex=forward`, or to a text with `?q=…`.

## Engineering notes

- **Scored by the organisers' code.** `isnad/official.py` runs the shared task's own `task2_scoring.py` on the dev split, and our scorer agrees with it to the last digit. Test-split predictions (`results/test_task_2_*.tsv`) are for the organisers' evaluator, because the test gold is withheld.
- **Same answer every run.** Candidate ties are broken by record id and scores are summed in a fixed order. The dev predictions hash identically under three different Python hash seeds.
- **HydraDB = reference.** The verifier gives identical verdicts from HydraDB and from an in-memory copy of the graph, on all 1,358 dev citations (`python -m isnad.parity`).

- **SelfGraph contribution ([selfgraph#1544](https://github.com/hydra-db/selfgraph/issues/1544)):** writing 339k relations with `insert.facts` slowed to 25 edges/s, because on every write the HydraDB store scans all existing edges of each source node to clear null columns, and on hub nodes (a book with 7,000 hadith) that scan exceeds HydraDB's 30 s query limit. Writing fresh relations without null fields, with eight batches in flight to share WAL flushes, runs at 435 edges/s (`isnad/graph_build.py`). The relation ids and the stored document match SelfGraph's own encoding, so `g.relations.list(...)` reads them back normally.
- Arabic normalisation (`isnad/norm.py`) removes diacritics and unifies the letter forms alif, ya, ta marbuta and hamza.
- Citation extraction (`isnad/extract.py`) is rule-based: quotation marks ﴿﴾ «» "", claimed sources from رواه/أخرجه/متفق عليه or a bracket, the narrator from a preceding عن.

## Credits

The data is from IslamicEval 2026 (Watheq Mansour et al.), released under CC BY 4.0: the Quran text and the six hadith books as distributed with the shared task. The graph database is HydraDB (ELv2) and the graph layer is SelfGraph (Apache-2.0).
