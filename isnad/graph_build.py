"""Write the hadith/Quran graph into HydraDB through SelfGraph.

Entities: Book, Hadith, Narrator, Surah, Verse.
Relations: Hadith -IN_BOOK-> Book, Narrator -NARRATED-> Hadith (pos = place in chain,
0 = closest to the compiler), Narrator -HEARD_FROM-> Narrator, Hadith -PARALLEL_OF-> Hadith
(score = shared-wording overlap), Verse -IN_SURAH-> Surah.
"""
from __future__ import annotations

import asyncio
import os
import sys
import time

from datetime import datetime, timezone

from selfgraph import HydraDBStore, SelfGraph
from selfgraph._serde import L_ENTITY, encode_relation_props
from selfgraph.ids import relation_id

from .corpus import BOOKS, ROOT, load

NS = os.environ.get("ISNAD_NAMESPACE", "isnad")
BATCH_REL = 1000  # SelfGraph issue #1476: create_edges breaks above 1,024 relations


def bolt_uri() -> str:
    return os.environ.get("HYDRADB_URI", "bolt://127.0.0.1:7687")


def token() -> str:
    t = os.environ.get("HYDRADB_TOKEN")
    if t:
        return t
    return (ROOT / ".hydradb" / "auth-token").read_text().strip()


def narrator_ids(corpus: dict) -> dict[str, str]:
    names = sorted({n for h in corpus["hadith"] for n in h["chain"]})
    return {n: f"narrator:n{i}" for i, n in enumerate(names)}


def facts(corpus: dict):
    nid = narrator_ids(corpus)
    ents = [{"id": f"book:{k}", "type": "Book", "name": en, "properties": {"arabic": ar}} for k, en, ar in BOOKS.values()]
    ents += [{"id": v, "type": "Narrator", "name": n} for n, v in nid.items()]
    ents += [{"id": f"hadith:{h['hid']}", "type": "Hadith", "name": h["hid"],
              "properties": {"book": h["book"], "number": h["number"] or 0}} for h in corpus["hadith"]]
    surahs = {v["surah"]: v["surah_name"] for v in corpus["verses"]}
    ents += [{"id": f"surah:{s}", "type": "Surah", "name": n, "properties": {"number": s}} for s, n in surahs.items()]
    ents += [{"id": f"verse:{v['vid']}", "type": "Verse", "name": v["vid"],
              "properties": {"surah": v["surah"], "ayah": v["ayah"]}} for v in corpus["verses"]]
    rels = []
    for h in corpus["hadith"]:
        hid = f"hadith:{h['hid']}"
        rels.append({"from_entity": hid, "type": "IN_BOOK", "to_entity": f"book:{h['book']}"})
        for pos, n in enumerate(h["chain"]):
            rels.append({"from_entity": nid[n], "type": "NARRATED", "to_entity": hid, "properties": {"pos": pos}})
        for a, b in zip(h["chain"], h["chain"][1:]):
            if a != b:
                rels.append({"from_entity": nid[a], "type": "HEARD_FROM", "to_entity": nid[b]})
    for a, b, sc in corpus["parallels"]:
        rels.append({"from_entity": f"hadith:{a}", "type": "PARALLEL_OF", "to_entity": f"hadith:{b}", "properties": {"score": sc}})
    for v in corpus["verses"]:
        rels.append({"from_entity": f"verse:{v['vid']}", "type": "IN_SURAH", "to_entity": f"surah:{v['surah']}"})
    # HEARD_FROM repeats across hadith; keep one edge per pair
    seen, uniq = set(), []
    for r in rels:
        k = (r["from_entity"], r["type"], r["to_entity"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return ents, uniq


def relation_rows(rels: list[dict]) -> list[tuple[str, str, str, dict]]:
    """Relations encoded exactly as SelfGraph stores a fresh, current relation (same ids, same document).
    Unset fields are left out rather than sent as None: a None makes the store scan every existing edge of the
    source to clear that column first, which on hub nodes (a book with 7,000 hadith) exceeds the 30 s limit."""
    now = datetime.now(timezone.utc)
    out = []
    for r in rels:
        props = encode_relation_props(ns=NS, id=relation_id(r["from_entity"], r["type"], r["to_entity"]), revision=1,
                                      properties=r.get("properties", {}), event_time=None, created_at=now,
                                      is_current=True, source_count=0)
        out.append((r["type"], r["from_entity"], r["to_entity"], {k: v for k, v in props.items() if v is not None}))
    return out


async def build(skip_entities: bool = False, start: int = 0, parallel: int = 8) -> None:
    """Entities go through insert.facts (validated, resolved). Relations are new by construction (one per
    distinct triple), so they go straight to SelfGraph's store layer in SelfGraph's own encoding:
    insert.facts pages through every existing edge of each source looking for rivals to retire
    (SelfGraph #1477, #1508), which makes a 339k-edge load quadratic."""
    corpus = load()
    ents, rels = facts(corpus)
    store = HydraDBStore(bolt_uri(), auth=("neo4j", token()))
    async with SelfGraph(store=store, namespace=NS) as g:
        t0 = time.time()
        if not skip_entities:
            for i in range(0, len(ents), 2000):
                await g.insert.facts({"entities": ents[i : i + 2000], "relations": []})
            print(f"entities {len(ents)} in {time.time()-t0:.0f}s", flush=True)
        t1 = time.time()
        rows = relation_rows(rels)
        # each HydraDB write waits for a WAL flush and writes in flight share one, so keep several batches in flight
        step = BATCH_REL * parallel
        for i in range(start, len(rows), step):
            chunk = [rows[j : j + BATCH_REL] for j in range(i, min(i + step, len(rows)), BATCH_REL)]
            try:
                await asyncio.gather(*(store.create_edges(NS, L_ENTITY, L_ENTITY, c) for c in chunk))
            except Exception as e:  # a write hit the 30 s limit under contention: MERGE is idempotent, redo one at a time
                print(f"retrying {i} serially after: {str(e)[:120]}", flush=True)
                for c in chunk:
                    for k in range(0, len(c), 250):
                        await store.create_edges(NS, L_ENTITY, L_ENTITY, c[k : k + 250])
            done = min(i + step, len(rows))
            print(f"relations {done}/{len(rows)} ({(done - start) / max(time.time() - t1, 1e-6):.0f}/s)", flush=True)
        print(f"relations {len(rows)} in {time.time()-t1:.0f}s; total {time.time()-t0:.0f}s", flush=True)
        # read back through SelfGraph's own API: this is an ordinary SelfGraph graph
        sample = await g.relations.list(to_entity=f"hadith:{corpus['hadith'][0]['hid']}", limit=10)
        items = getattr(sample, "items", sample)
        print("selfgraph read-back:", [(r.from_entity, r.type) for r in items][:5], flush=True)


if __name__ == "__main__":
    args = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    asyncio.run(build(skip_entities="--skip-entities" in sys.argv, start=int(args.get("--start", 0)),
                      parallel=int(args.get("--parallel", 8))))
