"""Retrieval baselines that use the same decision rules as Isnad, with evidence from search instead of the graph.

vector  : dense embeddings (paraphrase-multilingual-MiniLM-L12-v2), top-k passages
hybrid  : vector + rare-word (BM25-style) search fused with reciprocal rank, top-k passages
Evidence for attribution = the books and narrator chains printed on the retrieved passages.
"""
from __future__ import annotations

import collections
import difflib

import numpy as np

from isnad.corpus import BUILD, names_match, parse_chain
from isnad.norm import norm
from isnad.verify import _AR_DIGITS, Verdict, parse_books, parse_surah_claim, TextIndex, _q

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class VectorIndex:
    def __init__(self, corpus: dict):
        from fastembed import TextEmbedding

        self.model = TextEmbedding(MODEL)
        self.hadith = corpus["hadith"]
        self.verses = corpus["verses"]
        self.H = self._load_or_embed("emb_hadith.npy", [h["matn"][:600] or h["full"][:600] for h in self.hadith])
        self.V = self._load_or_embed("emb_verses.npy", [v["norm"] for v in self.verses])

    def _load_or_embed(self, name, texts):
        p = BUILD / name
        if p.exists():
            return np.load(p)
        X = np.array(list(self.model.embed(texts, batch_size=64)), dtype=np.float32)
        X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-9
        np.save(p, X)
        return X

    def q(self, text):
        cache = self.__dict__.setdefault("_qc", {})
        if text not in cache:
            x = np.array(list(self.model.embed([text])), dtype=np.float32)[0]
            cache[text] = x / (np.linalg.norm(x) + 1e-9)
        return cache[text]

    def warm(self, texts, batch=64):
        """Embed many queries in batches (several times faster than one by one); later q() calls hit the cache."""
        cache = self.__dict__.setdefault("_qc", {})
        todo = sorted({t for t in texts if t not in cache})
        for i in range(0, len(todo), 2048):
            part = todo[i : i + 2048]
            X = np.array(list(self.model.embed(part, batch_size=batch)), dtype=np.float32)
            X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-9
            cache.update(zip(part, X))

    def warm_for(self, cites):
        """The exact query strings RetrievalVerifier will send for these citations."""
        qs = []
        for c in cites:
            segs = {k: s["text"] for k, s in c["segs"].items()}
            qs.append(norm(segs.get("Ayah", "").translate(_AR_DIGITS)) if c["kind"] == "Ayah" else norm(segs.get("matn", "")))
        self.warm(qs)

    def top_hadith(self, text, k):
        s = self.H @ self.q(text)
        return [int(i) for i in np.argsort(-s, kind="stable")[:k]]

    def top_verses(self, text, k):
        s = self.V @ self.q(text)
        return [int(i) for i in np.argsort(-s, kind="stable")[:k]]


def _coverage(q: list[str], c: list[str]) -> float:
    if not q:
        return 0.0
    sm = difflib.SequenceMatcher(None, q, c, autojunk=False)
    return sum(b.size for b in sm.get_matching_blocks()) / len(q)


class RetrievalVerifier:
    """Same rules as Verifier; evidence = top-k retrieved passages, no graph walk."""

    def __init__(self, corpus, vindex: VectorIndex, mode="vector", k=5, fuzzy=0.9, fuzzy_min_words=6):
        self.v = vindex
        self.idx = TextIndex(corpus)
        self.mode, self.k, self.fuzzy, self.fmw = mode, k, fuzzy, fuzzy_min_words
        self.hadith, self.verses = corpus["hadith"], corpus["verses"]

    def _hadith_hits(self, qn):
        vec = self.v.top_hadith(qn, self.k * (2 if self.mode == "hybrid" else 1))
        if self.mode == "hybrid":
            lex = self.idx.closest_hadith(qn, self.k * 2)
            rrf = collections.Counter()
            for r, i in enumerate(vec):
                rrf[int(i)] += 1 / (60 + r)
            for r, i in enumerate(lex):
                rrf[int(i)] += 1 / (60 + r)
            return [i for i, _ in sorted(rrf.items(), key=lambda kv: (-round(kv[1], 12), kv[0]))[:self.k]]
        return [int(i) for i in vec]

    def check(self, kind, segs):
        return self.check_ayah(segs) if kind == "Ayah" else self.check_hadith(segs)

    def check_hadith(self, segs):
        out = {}
        qn = norm(segs.get("matn", ""))
        top = self._hadith_hits(qn)
        q = qn.split()
        verbatim = [i for i in top if qn and (qn in self.hadith[i]["matn"] or qn in self.hadith[i]["full"])]
        if not verbatim and len(q) >= self.fmw:
            verbatim = [i for i in top if max(_coverage(q, self.hadith[i]["matn"].split()), _coverage(q, self.hadith[i]["full"].split())) >= self.fuzzy]
        out["matn"] = Verdict("correct" if verbatim else "incorrect", "retrieved passage contains the quote" if verbatim else "no retrieved passage contains the quote", {"top": [self.hadith[i]["hid"] for i in top]})
        ev = verbatim or top
        if "claimed_source" in segs:
            claimed, _ = parse_books(segs["claimed_source"])
            have = {self.hadith[i]["book"] for i in ev}
            lab = "correct" if (not claimed or claimed <= have) else "incorrect"
            out["claimed_source"] = Verdict(lab, "books on retrieved passages", {"have": sorted(have)})
        if "isnad" in segs:
            quoted = parse_chain(norm(segs["isnad"]))
            names = {n for i in ev for n in self.hadith[i]["chain"]}
            lab = "correct" if (not quoted or any(names_match(quoted[-1], n) for n in names)) else "incorrect"
            out["isnad"] = Verdict(lab, "narrators on retrieved passages", {})
        return out

    def check_ayah(self, segs):
        out = {}
        text = segs.get("Ayah", "")
        qn = norm(text.translate(_AR_DIGITS))
        top = [int(i) for i in self.v.top_verses(qn, self.k)]
        if self.mode == "hybrid":
            lex = [self.idx.verse.get((s, a)) for (s, a, _) in self.idx.closest_verses(qn)]
            keys = [(v["surah"], v["ayah"]) for v in lex if v]
            top = top + [j for j, v in enumerate(self.verses) if (v["surah"], v["ayah"]) in keys]
        # a quote may span adjacent verses: also allow the retrieved verse plus its neighbours
        found = []
        for i in top:
            v = self.verses[i]
            window = " ".join(_q(self.verses[j]["norm"]) for j in range(max(0, i - 1), min(len(self.verses), i + 2)) if self.verses[j]["surah"] == v["surah"])
            if len(_q(qn)) >= 6 and _q(qn) in window:
                found.append((v["surah"], v["ayah"]))
        out["Ayah"] = Verdict("correct" if found else "incorrect", "", {"top": [(self.verses[i]["surah"], self.verses[i]["ayah"]) for i in top[:5]]})
        if "claimed_source" in segs:
            surah, nums = parse_surah_claim(segs["claimed_source"], self.idx.surah_names)
            locs = found or [(self.verses[i]["surah"], self.verses[i]["ayah"]) for i in top[:1]]
            if surah is None:
                lab = "correct"
            else:
                ok = [l for l in locs if l[0] == surah]
                lab = "correct" if ok and (not nums or any(abs(n - a) <= 1 for (_, a) in ok for n in nums)) else "incorrect"
            out["claimed_source"] = Verdict(lab, "", {"locs": locs})
        return out
