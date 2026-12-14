"""Verify Quran and hadith citations: text, claimed source, and narrator chain.

Text matching finds the canonical record(s) a quote comes from. Attribution checks
(which books carry this hadith, who narrated it, which surah/ayah a verse is) are
answered by walking the graph: Quote -> Hadith -PARALLEL_OF-> Hadith -IN_BOOK-> Book,
and Narrator -NARRATED-> Hadith.
"""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field

from .corpus import BOOKS, canon_name, names_match, parse_chain
from .norm import norm

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# ---------- claimed-source parsing ----------
_BOOK_PATTERNS = [
    ("bukhari", r"بخاري"),
    ("muslim", r"(?:^| )(?:صحيح |رواه |اخرجه |و|ل)?مسلم(?: |$)"),
    ("abudawud", r"(?:ابو|ابي|ابا) داود"),
    ("tirmidhi", r"ترمذي"),
    ("nasai", r"نسايي|نساي"),
    ("ibnmajah", r"ماجه|ماجة"),
]
_BOTH = re.compile(r"متفق عليه|الشيخان|الشيخين")
_OUTSIDE = re.compile(
    r"احمد|مسند|مالك|موطا|الدارمي|البيهقي|الحاكم|مستدرك|الطبراني|ابن حبان|ابن خزيمه|الدارقطني|البزار|ابو يعلي|"
    r"ابن ابي شيبه|عبد الرزاق|البغوي|ابو نعيم|الالباني|السيوطي|النووي|رياض|الاربعين"
)


def parse_books(claim: str) -> tuple[set[str], bool]:
    """Books from the six named in a claimed source, and whether it also names outside sources."""
    n = norm(claim.translate(_AR_DIGITS))
    books = {b for b, p in _BOOK_PATTERNS if re.search(p, n)}
    if _BOTH.search(n):
        books |= {"bukhari", "muslim"}
    return books, bool(_OUTSIDE.search(n))


def _hkey(hid: str) -> int:
    return int(hid.lstrip("h"))


# ---------- graph interface ----------
class Graph:
    """What the verifier asks the graph. Implemented in memory (tuning) and on HydraDB (runs)."""

    def books_of(self, hids: list[str], hops: int) -> dict[str, list[str]]:
        """book -> hadith ids carrying it, reachable from hids within `hops` PARALLEL_OF hops."""
        raise NotImplementedError

    def narrators_of(self, hids: list[str], hops: int) -> dict[str, list[str]]:
        """narrator name -> hadith ids, for hids and their parallels within `hops`."""
        raise NotImplementedError


class MemoryGraph(Graph):
    def __init__(self, corpus: dict, min_score: float = 0.5):
        self.h = {x["hid"]: x for x in corpus["hadith"]}
        self.par = collections.defaultdict(set)
        for a, b, sc in corpus["parallels"]:
            if sc >= min_score:
                self.par[a].add(b)
                self.par[b].add(a)

    def _reach(self, hids, hops):
        seen = set(hids)
        frontier = set(hids)
        for _ in range(hops):
            nxt = set()
            for x in frontier:
                nxt |= self.par[x]
            nxt -= seen
            seen |= nxt
            frontier = nxt
        return seen

    def books_of(self, hids, hops):
        out = collections.defaultdict(list)
        for x in self._reach(hids, hops):
            out[self.h[x]["book"]].append(x)
        return {k: sorted(v, key=_hkey) for k, v in sorted(out.items())}

    def narrators_of(self, hids, hops):
        out = collections.defaultdict(list)
        for x in self._reach(hids, hops):
            for n in self.h[x]["chain"]:
                out[n].append(x)
        return {k: sorted(set(v), key=_hkey) for k, v in sorted(out.items())}


# ---------- text index ----------
class TextIndex:
    """Finds canonical records whose text contains a quote (after normalization)."""

    def __init__(self, corpus: dict):
        self.hadith = corpus["hadith"]
        self.inv = collections.defaultdict(set)
        for i, h in enumerate(self.hadith):
            for w in set(h["full"].split()) | set(h["matn"].split()):
                self.inv[w].add(i)
        self.surah_text: dict[int, str] = {}
        self.surah_spans: dict[int, list[tuple[int, int, int]]] = {}
        self.surah_names: dict[int, str] = {}
        by = collections.defaultdict(list)
        for v in corpus["verses"]:
            by[v["surah"]].append(v)
            self.surah_names[v["surah"]] = v["surah_name"]
        self.verse = {(v["surah"], v["ayah"]): v for v in corpus["verses"]}
        for s, vs in by.items():
            parts, spans, pos = [], [], 0
            for v in vs:
                t = _q(v["norm"])
                spans.append((pos, pos + len(t), v["ayah"]))
                parts.append(t)
                pos += len(t) + 1
            self.surah_text[s] = " ".join(parts)
            self.surah_spans[s] = spans

    def find_hadith(self, quote_norm: str) -> list[int]:
        words = [w for w in quote_norm.split() if w]
        if len(words) < 2:
            return []
        cand = None
        for w in sorted(words, key=lambda w: len(self.inv.get(w, ())))[:4]:
            s = self.inv.get(w)
            if not s:
                return []
            cand = set(s) if cand is None else cand & s
            if not cand:
                return []
        return [i for i in sorted(cand) if quote_norm in self.hadith[i]["matn"] or quote_norm in self.hadith[i]["full"]]

    def near_verbatim(self, quote_norm: str, k: int = 5) -> tuple[list[int], float]:
        """Closest records whose words contain the quote's words in order; returns (ids, best ratio)."""
        import difflib
        q = quote_norm.split()
        if len(q) < 3:
            return [], 0.0
        best, ids = 0.0, []
        for i in self.closest_hadith(quote_norm, k):
            for field_ in ("matn", "full"):
                c = self.hadith[i][field_].split()
                sm = difflib.SequenceMatcher(None, q, c, autojunk=False)
                r = sum(b.size for b in sm.get_matching_blocks()) / len(q)
                if r > best + 1e-9:
                    best, ids = r, [i]
                elif abs(r - best) < 1e-9 and i not in ids:
                    ids.append(i)
        return ids, best

    def closest_hadith(self, quote_norm: str, k: int = 3) -> list[int]:
        """Nearest records by rare-word overlap, for quotes that are not verbatim."""
        words = sorted(set(quote_norm.split()))  # fixed order: same sums, same ties, on every run
        n = len(self.hadith)
        score = collections.Counter()
        for w in words:
            ids = self.inv.get(w)
            if not ids or len(ids) > 3000:
                continue
            idf = __import__("math").log(n / len(ids))
            for i in ids:
                score[i] += idf
        return [i for i, _ in sorted(score.items(), key=lambda kv: (-round(kv[1], 9), kv[0]))[:k]]

    def closest_verses(self, quote_norm: str) -> list[tuple[int, int, int]]:
        """Best verse by word overlap, as (surah, ayah, ayah)."""
        if not hasattr(self, "_vinv"):
            self._vinv = collections.defaultdict(set)
            for key, v in self.verse.items():
                for w in set(_q(v["norm"]).split()):
                    self._vinv[w].add(key)
        score = collections.Counter()
        for w in sorted(set(_q(quote_norm).split())):
            ids = self._vinv.get(w, ())
            if 0 < len(ids) < 800:
                for key in ids:
                    score[key] += 1.0 / len(ids) ** 0.5
        return [(s, a, a) for (s, a), _ in sorted(score.items(), key=lambda kv: (-round(kv[1], 9), kv[0]))[:3]]

    def find_verses(self, quote_norm: str) -> list[tuple[int, int, int]]:
        """(surah, first_ayah, last_ayah) for every place the quote occurs."""
        q = _q(quote_norm)
        if len(q) < 6:
            return []
        out = []
        for s, text in self.surah_text.items():
            start = text.find(q)
            while start != -1:
                end = start + len(q)
                ay = [a for (a0, a1, a) in self.surah_spans[s] if a0 < end and a1 > start]
                if ay:
                    out.append((s, ay[0], ay[-1]))
                start = text.find(q, start + 1)
        return out


def _q(s: str) -> str:
    """Quran-specific folding: drop digits (verse numbers) and hamza seats/variants."""
    s = re.sub(r"\d+", " ", s)
    s = s.replace("ء", "").replace("و ", "و ")
    return re.sub(r"\s+", " ", s).strip()


# ---------- surah claim parsing ----------
def _surah_key(name: str) -> str:
    n = norm(name)
    n = re.sub(r"^(سوره|سورة) ", "", n)
    n = n.replace("ء", "")
    return re.sub(r"^ال", "", n).replace(" ", "")


def parse_surah_claim(claim: str, names: dict[int, str]) -> tuple[int | None, list[int]]:
    c = claim.translate(_AR_DIGITS)
    nums = [int(x) for x in re.findall(r"\d+", c)]
    cn = norm(c)
    keys = {s: _surah_key(n) for s, n in names.items()}
    best = None
    for s, k in sorted(keys.items(), key=lambda kv: -len(kv[1])):
        for tok in re.split(r"[ ,:()\-]+", re.sub(r"\d+", " ", cn)):
            tk = re.sub(r"^ال", "", tok.replace("ء", ""))
            if tk and tk == k:
                best = s
                break
        if best:
            break
    if best is None and cn:
        flat = re.sub(r"^ال", "", re.sub(r"(سوره|سورة|الايه|ايه|الايات|ايات|\d+|[^ء-ي ])", " ", cn).strip().replace("ء", "")).replace(" ", "")
        for s, k in keys.items():
            if flat and (flat == k or (len(k) > 3 and flat.endswith(k))):
                best = s
                break
    if best is None and len(nums) >= 2 and 1 <= nums[0] <= 114:
        return nums[0], nums[1:]
    return best, nums


# ---------- verdicts ----------
@dataclass
class Verdict:
    label: str  # correct | incorrect
    reason: str
    evidence: dict = field(default_factory=dict)


@dataclass
class Settings:
    hops: int = 2  # walk depth for the claimed book
    isnad_hops: int | None = None  # walk depth for the named narrator (None: same as hops)
    source_rule: str = "all"  # all claimed in-corpus books must carry it | any
    isnad_rule: str = "companion"  # companion (last named) | all
    fuzzy: float = 1.0  # in-order word coverage that still counts as an attested wording
    fuzzy_min_words: int = 5
    near_k: int = 1  # closest records used for attribution when the text is not verbatim


class Verifier:
    def __init__(self, corpus: dict, graph: Graph, settings: Settings | None = None):
        self.idx = TextIndex(corpus)
        self.g = graph
        self.s = settings or Settings()
        self.hadith = corpus["hadith"]

    # each method returns {segment_type: Verdict}
    def check(self, kind: str, segs: dict[str, str]) -> dict[str, Verdict]:
        return self.check_ayah(segs) if kind == "Ayah" else self.check_hadith(segs)

    def check_ayah(self, segs):
        out = {}
        text = segs.get("Ayah", "")
        locs = self.idx.find_verses(norm(text.translate(_AR_DIGITS)))
        if locs:
            out["Ayah"] = Verdict("correct", "found verbatim in the Quran", {"locations": locs[:5]})
        else:
            out["Ayah"] = Verdict("incorrect", "this wording is not in the Quran", {})
        if "claimed_source" in segs:
            surah, nums = parse_surah_claim(segs["claimed_source"], self.idx.surah_names)
            exact = bool(locs)
            if not locs:
                locs = self.idx.closest_verses(norm(text.translate(_AR_DIGITS)))
            if not locs:
                out["claimed_source"] = Verdict("incorrect", "the quoted text is not a real verse", {})
            elif surah is None:
                out["claimed_source"] = Verdict("correct", "no surah named; nothing to contradict", {"locations": locs[:5]})
            else:
                ok_surah = [l for l in locs if l[0] == surah]
                if not ok_surah:
                    out["claimed_source"] = Verdict("incorrect", f"the verse is not in surah {surah}", {"claimed": surah, "locations": locs[:5]})
                elif not nums or any(a0 <= n <= a1 for (_, a0, a1) in ok_surah for n in nums):
                    out["claimed_source"] = Verdict("correct", "surah and verse number match", {"claimed": [surah, nums], "locations": ok_surah[:5]})
                else:
                    out["claimed_source"] = Verdict("incorrect", "right surah, wrong verse number", {"claimed": [surah, nums], "locations": ok_surah[:5]})
        return out

    def check_hadith(self, segs):
        out = {}
        mt = norm(segs.get("matn", ""))
        hits = self.idx.find_hadith(mt)
        how = "word for word"
        if not hits and self.s.fuzzy < 1.0:
            ids, ratio = self.idx.near_verbatim(mt)
            if ratio >= self.s.fuzzy and len(mt.split()) >= self.s.fuzzy_min_words:
                hits, how = ids, f"{round(ratio*100)}% of its words, in order"
        hids = [self.hadith[i]["hid"] for i in hits]
        if hits:
            out["matn"] = Verdict("correct", f"found in the hadith books ({how})", {"hadith": hids[:10]})
        else:
            out["matn"] = Verdict("incorrect", "this wording is not in the six hadith books", {})
        near = hits or self.idx.closest_hadith(mt, self.s.near_k)
        att_hids = hids or [self.hadith[i]["hid"] for i in near]
        if "claimed_source" in segs:
            claimed, outside = parse_books(segs["claimed_source"])
            if not near:
                out["claimed_source"] = Verdict("incorrect", "the quoted text is not a real hadith", {})
            else:
                found = self.g.books_of(att_hids, self.s.hops)
                have = set(found)
                if not claimed:
                    lab = "correct"
                    why = "names a source outside the six books" if outside else "no book from the six named"
                elif self.s.source_rule == "all":
                    lab = "correct" if claimed <= have else "incorrect"
                    why = "every named book carries this hadith" if lab == "correct" else f"not found in: {', '.join(sorted(claimed - have))}"
                else:
                    lab = "correct" if claimed & have else "incorrect"
                    why = "a named book carries this hadith" if lab == "correct" else "none of the named books carry it"
                out["claimed_source"] = Verdict(lab, why, {"claimed": sorted(claimed), "books": {b: v[:3] for b, v in found.items()}})
        if "isnad" in segs:
            quoted = parse_chain(norm(segs["isnad"]))
            if not near:
                out["isnad"] = Verdict("incorrect", "the quoted text is not a real hadith", {})
            elif not quoted:
                out["isnad"] = Verdict("correct", "no narrator named", {})
            else:
                nar = self.g.narrators_of(att_hids, self.s.hops if self.s.isnad_hops is None else self.s.isnad_hops)
                check = quoted[-1:] if self.s.isnad_rule == "companion" else quoted
                matched = {q: next((n for n in nar if names_match(q, n)), None) for q in check}
                lab = "correct" if all(matched.values()) else "incorrect"
                why = "narrator appears in this hadith's chains" if lab == "correct" else f"no chain has: {', '.join(q for q, m in matched.items() if not m)}"
                out["isnad"] = Verdict(lab, why, {"quoted": quoted, "matched": {q: (m, nar.get(m, [])[:3]) if m else None for q, m in matched.items()}})
        return out
