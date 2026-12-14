"""Isnad web app: paste text, get every Quran and hadith citation checked, with the path and the source."""
from __future__ import annotations

import os
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .corpus import BOOKS, load
from .extract import find
from .verify import MemoryGraph, Settings, Verifier, parse_books

WEB = Path(__file__).resolve().parent.parent / "web"
SETTINGS = Settings(hops=2, near_k=3, fuzzy=0.9, fuzzy_min_words=6)
BOOK_NAME = {k: (en, ar) for k, en, ar in BOOKS.values()}

corpus = load()
if os.environ.get("ISNAD_GRAPH", "hydradb") == "memory":
    graph = MemoryGraph(corpus, 0.25)
else:
    from .hydra import HydraGraph

    graph = HydraGraph(0.25)
verifier = Verifier(corpus, graph, SETTINGS)
H = {h["hid"]: h for h in corpus["hadith"]}
V = {(v["surah"], v["ayah"]): v for v in corpus["verses"]}

app = FastAPI(title="Isnad")


class In(BaseModel):
    text: str


def _hadith_card(hid):
    h = H[hid]
    en, ar = BOOK_NAME[h["book"]]
    return {"id": hid, "book": h["book"], "book_en": en, "book_ar": ar, "number": h["number"], "chapter": h["chapter"],
            "chain": h["chain"], "text": h["display"]}


def _explain(c, v):
    """Turn verdicts into plain-English lines plus the evidence the UI draws."""
    res = {"kind": c["kind"], "quote": c["quote"], "start": c["start"], "end": c["end"],
           "claimed_source": c["claimed_source"], "isnad": c["isnad"], "checks": [], "records": [], "verses": [], "books": {}}
    main = v.get("Ayah" if c["kind"] == "Ayah" else "matn")
    fake = main is not None and main.label != "correct"
    for typ, vd in v.items():
        if fake and typ in ("claimed_source", "isnad"):
            # the benchmark scores attribution as if the text were real; a user must not see a tick here
            res["checks"].append({"part": typ, "label": "unverified", "reason": "can't confirm, because the quoted wording itself is not in the books"})
        else:
            res["checks"].append({"part": typ, "label": vd.label, "reason": vd.reason})
    if c["kind"] == "Ayah":
        cs = v.get("claimed_source")
        # when the claimed reference is right, show that occurrence (a phrase can repeat, e.g. 94:5 and 94:6)
        locs = cs.evidence.get("locations") if cs and cs.label == "correct" and cs.evidence.get("claimed") else None
        claimed = cs.evidence.get("claimed") if cs else None
        if locs and isinstance(claimed, list) and claimed[1]:
            nums = set(claimed[1]) if isinstance(claimed[1], (list, tuple, set)) else {claimed[1]}
            locs = sorted(locs, key=lambda l: not any(l[1] <= n <= l[2] for n in nums))
        locs = locs or ((v.get("Ayah").evidence.get("locations") or []) if v.get("Ayah") else [])
        if not locs and v.get("claimed_source"):
            locs = v["claimed_source"].evidence.get("locations") or []
        if not locs:
            locs = verifier.idx.closest_verses(c["quote"])[:1]
        for (s, a0, a1) in locs[:2]:
            vs = [V[(s, a)] for a in range(a0, a1 + 1) if (s, a) in V]
            res["verses"].append({"surah": s, "surah_name": vs[0]["surah_name"] if vs else "", "from": a0, "to": a1,
                                  "text": " ".join(x["text"] for x in vs), "url": f"https://quran.com/{s}/{a0}"})
    else:
        m = v.get("matn")
        hids = (m.evidence.get("hadith") or []) if m else []
        exact = m is not None and m.label == "correct"
        if not hids:
            near = verifier.idx.near_verbatim(c["quote"].strip() and __import__("isnad.norm", fromlist=["norm"]).norm(c["quote"]))[0][:1]
            hids = [verifier.hadith[i]["hid"] for i in near]
        res["exact"] = exact
        res["records"] = [_hadith_card(h) for h in hids[:2]]
        if hids:
            books = graph.books_of(hids[:3], SETTINGS.hops)
            # the records shown on the card come first, so a chip's number is the record the reader opens
            shown = {x: i for i, x in enumerate(hids)}
            res["books"] = {b: [n for n in (_hadith_card(x)["number"] for x in sorted(ids, key=lambda x: shown.get(x, 99))[:3]) if n]
                            for b, ids in sorted(books.items(), key=lambda kv: min(shown.get(x, 99) for x in kv[1]))}
            res["books_en"] = {b: BOOK_NAME[b][0] for b in books}
        iv = v.get("isnad")
        if iv and iv.evidence.get("matched"):
            res["narrators"] = {q: (m[0] if m else None) for q, m in iv.evidence["matched"].items()}
        # a source Isnad does not cover (Ahmad, Malik, ...): never call that hadith fake
        res["outside"] = bool(c["claimed_source"]) and parse_books(c["claimed_source"])[1] and not exact
    res["reply"] = _reply_line(c, v, res)
    return res


def _short(q, n=70):
    q = " ".join(q.split())
    return q if len(q) <= n else q[:n].rsplit(" ", 1)[0] + " …"


def _reply_line(c, v, res):
    """One Arabic line for a reply to the group: what was checked and what is true. Never says 'fabricated'."""
    lab = {x["part"]: x["label"] for x in res["checks"]}
    if c["kind"] == "Ayah":
        q = f"﴿{_short(c['quote'])}﴾"
        ref = ""
        if res["verses"]:
            x = res["verses"][0]
            ref = f"سورة {x['surah_name']}: {x['from']}" + (f"–{x['to']}" if x["to"] != x["from"] else "")
        if lab.get("Ayah") != "correct":
            return f"❌ {q} ليست بلفظ القرآن." + (f" الأقرب: {ref}" if ref else "")
        if lab.get("claimed_source") == "incorrect":
            return f"⚠️ {q} الآية صحيحة، وموضعها: {ref}"
        return f"✅ {q} {ref}"
    q = f"«{_short(c['quote'])}»"
    books = res.get("books") or {}
    where = "، ".join(f"{BOOK_NAME[b][1]}" + (f" ({n[0]})" if n else "") for b, n in list(books.items())[:4])
    if lab.get("matn") != "correct":
        if res.get("outside"):
            return f"❔ {q} ليس في الكتب الستة، ويُنسب إلى «{c['claimed_source']}» وهو خارج ما نتحقق منه."
        return f"❌ {q} لم نجده بهذا اللفظ في الكتب الستة."
    if lab.get("claimed_source") == "incorrect":
        return f"⚠️ {q} النص موجود، ومصدره: {where}"
    if lab.get("isnad") == "incorrect":
        return f"⚠️ {q} النص موجود في {where}، لكن لم نجد الراوي المذكور في أسانيده."
    return f"✅ {q} في {where}"


@app.post("/api/check")
def check(body: In):
    t = time.time()
    text = body.text[:20000]
    found = find(text)
    out = []
    for c in found:
        kinds = [c["kind"]] if c["kind"] else ["Ayah", "Hadith"]
        best = None
        for kind in kinds:
            segs = {"Ayah" if kind == "Ayah" else "matn": c["quote"]}
            if c["claimed_source"]:
                segs["claimed_source"] = c["claimed_source"]
            if c["isnad"] and kind == "Hadith":
                segs["isnad"] = c["isnad"]
            v = verifier.check(kind, segs)
            main = v.get("Ayah" if kind == "Ayah" else "matn")
            if best is None or (main and main.label == "correct"):
                best = (kind, v)
            if main and main.label == "correct":
                break
        c = {**c, "kind": best[0]}
        out.append(_explain(c, best[1]))
    return JSONResponse({"citations": out, "ms": round((time.time() - t) * 1000)})


@app.get("/api/health")
def health():
    return {"ok": True, "graph": type(graph).__name__, "hadith": len(H), "verses": len(V)}


app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")
