"""Block-local, indexed Kuratowski conflict hypergraph.

Vertices are original graph edges; hyperedges are verified subdivisions of K5
or K3,3. All cuts and packing bounds are sound, but the pool need not be complete.
"""

from collections import Counter, defaultdict

import networkx as nx

from algoritma import kenar, sertifika_coz


class ConflictHypergraph:
    def __init__(self, original_edges):
        self.original = frozenset(kenar(*e) for e in original_edges)
        self._certificates = {}
        self._index = defaultdict(set)
        self._sources = defaultdict(set)
        self._packing = None

    @staticmethod
    def _key(w):
        return len(w), tuple(sorted(w))

    def __len__(self):
        return len(self._certificates)

    def certificates(self):
        return tuple(sorted(self._certificates, key=self._key))

    def add(self, edges, source="search"):
        """Validate the exact subdivision before admitting a new constraint."""
        w = frozenset(kenar(*e) for e in edges)
        if not w or not w <= self.original:
            raise ValueError("Sertifika orijinal grafın boş olmayan altgrafı olmalı")
        if w in self._certificates:
            self._sources[w].add(source)
            return False
        try:
            kind, _, _ = sertifika_coz(nx.Graph(sorted(w)))
        except (RuntimeError, ValueError, StopIteration) as exc:
            raise ValueError("Geçersiz Kuratowski sertifikası") from exc
        self._certificates[w] = kind
        self._sources[w].add(source)
        for e in w:
            self._index[e].add(w)
        self._packing = None
        return True

    def related(self, edges):
        """Unique certificates incident to at least one selected original edge."""
        hits = set()
        for e in edges:
            hits.update(self._index.get(kenar(*e), ()))
        return tuple(sorted(hits, key=self._key))

    def contained(self, candidate):
        """Return a deterministic certificate contained entirely in candidate."""
        f = frozenset(candidate)
        counts = Counter(w for e in f for w in self._index.get(e, ()))
        hits = (w for w, count in counts.items() if count == len(w))
        return min(hits, key=self._key, default=None)

    def heat(self):
        return Counter({e: len(ws) for e, ws in self._index.items()})

    def packing(self):
        """Greedy edge-disjoint certificate packing: a valid deletion lower bound."""
        if self._packing is None:
            used = set()
            chosen = []
            for w in self.certificates():
                if not used.intersection(w):
                    chosen.append(w)
                    used.update(w)
            self._packing = tuple(chosen)
        return self._packing

    def summary(self, limit=20):
        """Bounded, JSON-ready diagnostic view; optimization uses the entire pool."""
        ws = self.certificates()
        ids = {w: i + 1 for i, w in enumerate(ws)}
        rows = []
        for w in ws[:limit]:
            overlaps = [x for x in self.related(w) if x != w]
            rows.append(
                {
                    "id": ids[w],
                    "type": self._certificates[w],
                    "edges": [list(e) for e in sorted(w)],
                    "sources": sorted(self._sources[w]),
                    "overlap_count": len(overlaps),
                    "overlaps": [
                        {"id": ids[x], "shared_edges": len(w & x)}
                        for x in overlaps[:limit]
                    ],
                }
            )
        return {
            "certificate_count": len(ws),
            "indexed_edges": len(self._index),
            "incidences": sum(len(v) for v in self._index.values()),
            "packing_lower_bound": len(self.packing()),
            "types": dict(Counter(self._certificates.values())),
            "sources": dict(Counter(s for w in ws for s in self._sources[w])),
            "certificates": rows,
            "truncated": len(ws) > limit,
        }
