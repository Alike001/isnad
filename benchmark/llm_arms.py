"""Same-LLM comparison: the model labels each segment, given either vector-RAG passages or Isnad's graph evidence.

Replies are cached in benchmark/llm_cache/<arm>.jsonl so `make eval` replays them without a key.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from pathlib import Path

import httpx

from isnad.corpus import ROOT
from isnad.norm import norm

MODEL = os.environ.get("ISNAD_LLM", "openai/gpt-oss-120b")
BATCH = 4  # citations per request: the free tier caps requests per day, not citations
CACHE = ROOT / "benchmark" / "llm_cache"
PRICE = {"openai/gpt-oss-20b": (0.075, 0.30), "openai/gpt-oss-120b": (0.15, 0.60)}  # USD per 1M tokens (in, out), Groq list price

SYSTEM = (
    "You verify citations of the Quran and hadith in an AI-written answer against EVIDENCE from the canonical "
    "sources. For each segment, answer correct or incorrect.\n"
    "- Ayah / matn: correct only if the quoted wording is attested in the evidence (minor spelling and diacritic "
    "differences are fine; changed or invented words are not).\n"
    "- claimed_source: correct if every named book/surah/verse number fits the evidence for this text.\n"
    "- isnad: correct if the named narrator narrates this hadith in the evidence.\n"
    'Reply with JSON only, like {"matn": "correct", "claimed_source": "incorrect"}.'
)


def sample(cites, n=196, seed=13):
    """Stratified: half Quran, half hadith, preferring citations with attribution segments."""
    rng = random.Random(seed)
    ay = [c for c in cites if c["kind"] == "Ayah" and "claimed_source" in c["segs"]]
    ha = [c for c in cites if c["kind"] == "Hadith" and ("claimed_source" in c["segs"] or "isnad" in c["segs"])]
    return rng.sample(ay, min(n // 2, len(ay))) + rng.sample(ha, min(n - n // 2, len(ha)))


def rag_evidence(rv, c) -> str:
    segs = {k: v["text"] for k, v in c["segs"].items()}
    lines = []
    if c["kind"] == "Ayah":
        for i in rv.v.top_verses(norm(segs.get("Ayah", "")), 5):
            v = rv.verses[int(i)]
            lines.append(f"[Quran {v['surah_name']} {v['surah']}:{v['ayah']}] {v['text']}")
    else:
        for i in rv._hadith_hits(norm(segs.get("matn", ""))):
            h = rv.hadith[i]
            lines.append(f"[{h['book']} #{h['number']}] narrators: {' <- '.join(h['chain'])} | text: {h['display'][:500]}")
    return "\n".join(lines)


def graph_evidence(verifier, c) -> str:
    segs = {k: v["text"] for k, v in c["segs"].items()}
    v = verifier.check(c["kind"], segs)
    lines = []
    for typ, vd in v.items():
        lines.append(f"{typ}: graph says {vd.label} ({vd.reason}); facts: {json.dumps(vd.evidence, ensure_ascii=False)[:700]}")
    if c["kind"] == "Hadith":
        hid = (v.get("matn").evidence.get("hadith") or [None])[0] if v.get("matn") else None
        if hid:
            h = next(x for x in verifier.hadith if x["hid"] == hid)
            lines.append(f"matched record [{h['book']} #{h['number']}] text: {h['display'][:500]}")
    return "\n".join(lines)


def _prompt(c, evidence):
    segs = "\n".join(f"- {k}: {v['text']}" for k, v in c["segs"].items())
    return f"QUESTION ASKED: {c.get('question','')}\nSEGMENTS:\n{segs}\n\nEVIDENCE:\n{evidence}"


def ask(arm, c, evidence, key=None):
    CACHE.mkdir(parents=True, exist_ok=True)
    prompt = _prompt(c, evidence)
    h = hashlib.sha256((MODEL + SYSTEM + prompt).encode()).hexdigest()[:16]
    path = CACHE / f"{arm}.jsonl"
    if path.exists():
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            if r["hash"] == h:
                return r
    key = key or os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("no cached reply and no GROQ_API_KEY")
    for attempt in range(8):
        t = time.time()
        resp = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": MODEL, "temperature": 0, "max_tokens": 1200, "reasoning_effort": "low",
                  "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]},
            timeout=120,
        )
        if resp.status_code == 429:
            time.sleep(float(resp.headers.get("retry-after", 8)) + 1)
            continue
        resp.raise_for_status()
        j = resp.json()
        text = j["choices"][0]["message"]["content"] or ""
        m = re.search(r"\{.*\}", text, re.S)
        try:
            labels = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            labels = {}
        r = {"hash": h, "rid": c["rid"], "aid": c["aid"], "labels": labels, "raw": text[:400],
             "in": j["usage"]["prompt_tokens"], "out": j["usage"]["completion_tokens"], "secs": round(time.time() - t, 2)}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return r
    raise RuntimeError("rate limited too long")


def cost(r):
    pin, pout = PRICE.get(MODEL, (0, 0))
    return (r["in"] * pin + r["out"] * pout) / 1e6


BATCH_SYSTEM = SYSTEM.replace(
    'Reply with JSON only, like {"matn": "correct", "claimed_source": "incorrect"}.',
    'Several citations follow, numbered C1, C2, ... Judge each one only from its own evidence. '
    'Reply with JSON only, one object per citation, like '
    '{"C1": {"matn": "correct", "claimed_source": "incorrect"}, "C2": {"Ayah": "correct"}}. '
    'Use exactly the segment names given for each citation.')


def ask_batch(arm, cites, evidences, key=None):
    """One request for several citations; returns one reply dict per citation (labels, tokens and time shared out)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    prompt = "\n\n".join(f"=== C{i+1}\n" + _prompt(c, e) for i, (c, e) in enumerate(zip(cites, evidences)))
    h = hashlib.sha256((MODEL + BATCH_SYSTEM + prompt).encode()).hexdigest()[:16]
    path = CACHE / f"{arm}.jsonl"
    ids = [[c["rid"], c["aid"]] for c in cites]
    if path.exists():
        by_ids = None
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            if r["hash"] == h:
                return _split(r, len(cites))
            if r.get("ids") == ids:
                by_ids = r  # same citations; evidence wording drifted (e.g. tie order before the determinism fix)
        if by_ids is not None:
            return _split(by_ids, len(cites))
    key = key or os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("no cached reply and no GROQ_API_KEY")
    for attempt in range(12):
        t = time.time()
        resp = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": MODEL, "temperature": 0, "max_tokens": 3000, "reasoning_effort": "low",
                  "messages": [{"role": "system", "content": BATCH_SYSTEM}, {"role": "user", "content": prompt}]},
            timeout=180,
        )
        if resp.status_code == 429:
            wait = float(resp.headers.get("retry-after", 10))
            if "per day" in resp.text:
                raise RuntimeError(f"daily limit reached: {resp.text[:160]}")
            time.sleep(min(wait, 120) + 1)
            continue
        resp.raise_for_status()
        j = resp.json()
        text = j["choices"][0]["message"]["content"] or ""
        m = re.search(r"\{.*\}", text, re.S)
        try:
            labels = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            labels = {}
        r = {"hash": h, "ids": ids, "model": MODEL, "prompt": prompt, "labels": labels, "raw": text[:600],
             "in": j["usage"]["prompt_tokens"], "out": j["usage"]["completion_tokens"], "secs": round(time.time() - t, 2)}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return _split(r, len(cites))
    raise RuntimeError("rate limited too long")


def _split(r, n):
    out = []
    for i in range(n):
        lab = r["labels"].get(f"C{i+1}") or {}
        out.append({"labels": lab if isinstance(lab, dict) else {}, "in": r["in"] / n, "out": r["out"] / n, "secs": r["secs"] / n})
    return out


def run_arm(arm, cites, evidence_fn, key=None, progress=False):
    """All replies for an arm, batched. Stops cleanly at the daily limit; returns what it has."""
    replies = {}
    for i in range(0, len(cites), BATCH):
        part = cites[i : i + BATCH]
        try:
            rs = ask_batch(arm, part, [evidence_fn(c) for c in part], key)
        except RuntimeError as e:
            if progress:
                print("stopped:", e, flush=True)
            break
        for c, r in zip(part, rs):
            replies[(c["rid"], c["aid"])] = r
        if progress:
            print(arm, len(replies), flush=True)
    return replies
