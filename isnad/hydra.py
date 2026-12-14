"""The verifier's graph questions, answered by Cypher over the SelfGraph graph stored in HydraDB."""
from __future__ import annotations

import collections
import json

from neo4j import GraphDatabase
from selfgraph.stores.hydradb import _sk

from .graph_build import NS, bolt_uri, token
from .verify import Graph, _hkey

_HOP_OUT = ("MATCH (a:Entity)-[r:RELATES]->(b:Entity) WHERE a.id IN $ids AND r.etype = 'PARALLEL_OF' "
            "RETURN r.fa AS a, r.tb AS b, r.doc AS doc")
_HOP_IN = ("MATCH (a:Entity)-[r:RELATES]->(b:Entity) WHERE b.id IN $ids AND r.etype = 'PARALLEL_OF' "
           "RETURN r.fa AS a, r.tb AS b, r.doc AS doc")
_BOOKS = ("MATCH (h:Entity)-[r:RELATES]->(k:Entity) WHERE h.id IN $ids AND r.etype = 'IN_BOOK' "
          "RETURN r.fa AS h, r.tb AS book")
_NARR = ("MATCH (n:Entity)-[r:RELATES]->(h:Entity) WHERE h.id IN $ids AND r.etype = 'NARRATED' "
         "RETURN r.fa AS n, r.tb AS h")
_NAMES = "MATCH (n:Entity) WHERE n.id IN $ids RETURN n.sid AS sid, n.doc AS doc"


class HydraGraph(Graph):
    def __init__(self, min_score: float = 0.25, uri: str | None = None, tok: str | None = None):
        self.d = GraphDatabase.driver(uri or bolt_uri(), auth=("neo4j", tok or token()))
        self.min_score = min_score
        self.names: dict[str, str] = {}
        self.queries = 0

    def _run(self, q, sids):
        self.queries += 1
        with self.d.session() as s:
            return [dict(r) for r in s.run(q, ids=[_sk(NS, x) for x in sids])]

    def reach(self, hids, hops):
        sids = {f"hadith:{h}" for h in hids}
        seen, frontier = set(sids), set(sids)
        for _ in range(hops):
            if not frontier:
                break
            nxt = set()
            for q, far in ((_HOP_OUT, "b"), (_HOP_IN, "a")):
                for r in self._run(q, list(frontier)):
                    props = json.loads(json.loads(r["doc"]).get("properties_json") or "{}")
                    if props.get("score", 0) >= self.min_score:
                        nxt.add(r[far])
            nxt -= seen
            seen |= nxt
            frontier = nxt
        return seen

    def books_of(self, hids, hops):
        out = collections.defaultdict(list)
        for r in self._run(_BOOKS, list(self.reach(hids, hops))):
            out[r["book"].split(":", 1)[1]].append(r["h"].split(":", 1)[1])
        return {k: sorted(set(v), key=_hkey) for k, v in sorted(out.items())}

    def narrators_of(self, hids, hops):
        rows = self._run(_NARR, list(self.reach(hids, hops)))
        need = [r["n"] for r in rows if r["n"] not in self.names]
        if need:
            for r in self._run(_NAMES, list(set(need))):
                self.names[r["sid"]] = json.loads(r["doc"])["name"]
        out = collections.defaultdict(list)
        for r in rows:
            out[self.names[r["n"]]].append(r["h"].split(":", 1)[1])
        return {k: sorted(set(v), key=_hkey) for k, v in sorted(out.items())}
