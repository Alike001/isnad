"""Parse the IslamicEval 2026 corpora (six hadith books + Quran) into graph-ready records.

Hadith records carry: book, number, chapter, narrator chain (isnad) and text (matn).
Parallels link the same saying across books ("same hadith, other wording").
"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

from .norm import norm

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "Corpora"
BUILD = ROOT / "data" / "build"

BOOKS = {
    1: ("bukhari", "Sahih al-Bukhari", "صحيح البخاري"),
    2: ("muslim", "Sahih Muslim", "صحيح مسلم"),
    3: ("abudawud", "Sunan Abi Dawud", "سنن أبي داود"),
    4: ("tirmidhi", "Jami at-Tirmidhi", "جامع الترمذي"),
    5: ("nasai", "Sunan an-Nasai", "سنن النسائي"),
    6: ("ibnmajah", "Sunan Ibn Majah", "سنن ابن ماجه"),
}

# transmission words that separate narrator names in a chain (normalized forms)
_TX = (
    "حدثنا حدثني حدثه حدثهم حدثتني حدثتنا اخبرنا اخبرني اخبره اخبرته اخبرتني انبانا انباني "
    "عن سمعت سمع سمعنا قال قالت قالا قالوا يقول تقول يقولون يخبر يحدث ان انه انها انهما ح ثنا نا "
    "رفعه يرفعه يبلغ به حدث"
).split()
_TX_RE = re.compile(r"(?:^| )(?:" + "|".join(sorted(set(_TX), key=len, reverse=True)) + r")(?= |$)")
_HONOR = re.compile(r"\b(?:رضي الله (?:تعالي )?عن(?:ه|ها|هما|هم)|رحمه الله|عليه السلام|صلي الله عليه وسلم)\b")
_STOP_IN_NAME = {"رسول", "النبي", "نبي", "الله", "يعني", "هو", "وهو", "قال", "ذلك", "هذا", "انه", "في", "من", "الي", "علي", "شيخ", "رجل", "امراه", "ابيه", "جده", "امه", "اخيه"}
_PROPHET = re.compile(r"(?:رسول الله|النبي|نبي الله)")


def canon_name(s: str) -> str:
    """Canonical form of a narrator name: case endings unified (ابي/ابا -> ابو), ابن -> بن."""
    s = norm(s)
    s = _HONOR.sub(" ", s)
    s = re.sub(r"\bعبد(الله|الرحمن|العزيز|الملك|الرزاق|الصمد|الوهاب)\b", r"عبد \1", s)
    s = re.sub(r"^(?:و?رواه|و?روي|حديث|ام المومنين|امير المومنين|الصحابي|الصحابيه|سيدنا|السيده)\s+", "", s)
    s = re.sub(r"\s+(?:ام المومنين|الانصاري|الانصاريه)$", "", s) if len(s.split()) > 2 else s
    toks = []
    for t in s.split():
        if t in ("ابي", "ابا"):
            t = "ابو"
        if t == "ابن":
            t = "بن"
        if t.startswith("و") and len(t) > 3 and not toks and t[1:] in ("ابو", "عن"):
            t = t[1:]
        toks.append(t)
    return " ".join(toks).strip()


GENERIC = {"عبد الله", "محمد", "عبد الرحمن", "احمد", "علي", "عمر", "عثمان", "ابراهيم", "سعيد", "سفيان", "يحيي", "عبد الملك", "الحسن", "ابو بكر", "ابيه", "جده"}


def names_match(quoted: str, chain_name: str) -> bool:
    """Does a name quoted in a citation refer to this chain narrator? Bare common names never match a longer one."""
    q, c = quoted, chain_name
    if not q or not c:
        return False
    if q == c:
        return True
    if c in GENERIC or q in GENERIC:
        return False
    if c.endswith(" " + q) or c.startswith(q + " ") or q.startswith(c + " ") or (" " + q + " ") in (" " + c + " "):
        return True
    # "عبد الله بن عمر" vs "بن عمر"; "انس بن مالك" vs "انس"
    if c.startswith("بن ") and q.endswith(" " + c):
        return True
    if q.startswith("بن ") and c.endswith(" " + q):
        return True
    return False


def parse_chain(isnad_norm: str) -> list[str]:
    """Split a normalized isnad into narrator names, earliest transmitter last."""
    cut = _PROPHET.search(isnad_norm)
    text = isnad_norm[: cut.start()] if cut else isnad_norm
    text = _HONOR.sub(" ", text)
    pieces = _TX_RE.split(" " + text + " ")
    out: list[str] = []
    for p in pieces:
        p = p.strip()
        if not p:
            continue
        words = p.split()
        while words and words[0] in _STOP_IN_NAME:
            words.pop(0)
        if not words or len(words) > 7:
            continue
        if any(w in ("رسول", "النبي") for w in words):
            continue
        name = canon_name(" ".join(words))
        if len(name) >= 3 and not name.isdigit() and name not in out:
            out.append(name)
    return out


_NUM_RE = re.compile(r"(\d+)\s*(?:/\s*\d+\s*)?-\s")


def _split_record(h: dict) -> tuple[str, int | None, str, str, str]:
    """Return (chapter, number, isnad_norm, matn_norm, matn_display)."""
    txt = h["hadithTxt"] or ""
    title = h.get("title") or ""
    chapter = title.split(" - ", 1)[1] if " - " in title else title
    m = _NUM_RE.search(txt)
    number = int(m.group(1)) if m else None
    body = txt[m.end():] if m else txt
    body_n = norm(body)
    matn_disp = (h.get("Matn") or "").strip()
    matn_n = norm(matn_disp)
    isnad_n = ""
    if matn_n:
        head = " ".join(matn_n.split()[:4])
        i = body_n.find(head)
        isnad_n = body_n[:i].strip() if i > 0 else ""
    else:
        cut = _PROPHET.search(body_n)
        if cut:
            j = body_n.find(" ", cut.end() + 1)
            isnad_n = body_n[: cut.end()]
            matn_n = body_n[cut.end():].strip()
        else:
            matn_n = body_n
        matn_disp = body.strip()
    return chapter, number, isnad_n, matn_n, matn_disp


def shingles(words: list[str], k: int = 3) -> set[str]:
    return {" ".join(words[i : i + k]) for i in range(max(1, len(words) - k + 1))}


def build() -> dict:
    BUILD.mkdir(parents=True, exist_ok=True)
    H = json.load(open(RAW / "six_hadith_books.json", encoding="utf-8"))
    hadith = []
    for h in H:
        book = int(h["BookID"])
        chapter, number, isnad_n, matn_n, matn_disp = _split_record(h)
        hadith.append({
            "hid": f"h{h['hadithID']}",
            "book": BOOKS[book][0],
            "number": number,
            "chapter": chapter,
            "isnad": isnad_n,
            "chain": parse_chain(isnad_n),
            "matn": matn_n,
            "full": norm(h["hadithTxt"] or ""),
            "display": matn_disp[:1500],
        })

    # parallels: same saying in other books (or other chains in the same book)
    sh = [shingles(x["matn"].split()) for x in hadith]
    df = collections.Counter(s for S in sh for s in S)
    inv = collections.defaultdict(list)
    for i, S in enumerate(sh):
        for s in S:
            if 2 <= df[s] <= 60:
                inv[s].append(i)
    pair = collections.Counter()
    for ids in inv.values():
        for a in range(len(ids)):
            for b in range(a + 1, len(ids)):
                pair[(ids[a], ids[b])] += 1
    parallels = []
    for (a, b), n in pair.items():
        if n < 3:
            continue
        score = n / min(len(sh[a]), len(sh[b]))
        if score >= 0.2:
            parallels.append((hadith[a]["hid"], hadith[b]["hid"], round(score, 3)))

    Q = json.load(open(RAW / "quranic_verses.json", encoding="utf-8"))
    verses = [{
        "vid": f"v{v['surah_id']}_{v['ayah_id']}", "surah": v["surah_id"], "surah_name": v["surah_name"],
        "ayah": v["ayah_id"], "text": v["ayah_text"], "norm": norm(v["ayah_text"]),
    } for v in Q]

    out = {"hadith": hadith, "parallels": parallels, "verses": verses}
    json.dump(out, open(BUILD / "corpus.json", "w", encoding="utf-8"), ensure_ascii=False)
    return out


def load() -> dict:
    p = BUILD / "corpus.json"
    return json.load(open(p, encoding="utf-8")) if p.exists() else build()


if __name__ == "__main__":
    import time
    t = time.time()
    c = build()
    chains = [len(h["chain"]) for h in c["hadith"]]
    print(f"hadith={len(c['hadith'])} parallels={len(c['parallels'])} verses={len(c['verses'])} "
          f"avg_chain={sum(chains)/len(chains):.1f} empty_chain={chains.count(0)} in {time.time()-t:.0f}s")
    for h in c["hadith"][96:99]:
        print(h["book"], h["number"], "|", " <- ".join(h["chain"]), "|", h["matn"][:60])
