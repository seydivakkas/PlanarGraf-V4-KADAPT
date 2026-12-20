"""Bounded, thread-safe block cache for incremental MPS optimization.

An optimization run reads a stable snapshot. Exact block matches may reuse a
sound bound. Changed blocks reuse only surviving edges and validated witnesses;
a union of cached solutions from different graphs is NOT presumed planar.
"""

from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock


@dataclass(frozen=True)
class BlockState:
    original: frozenset
    kept: frozenset
    upper: int
    witnesses: frozenset


class IncrementalCache:
    def __init__(self, capacity=128):
        if capacity < 1:
            raise ValueError("Pozitif önbellek kapasitesi gerekli")
        self.capacity = capacity
        self._data = OrderedDict()
        self._lock = RLock()

    def clear(self):
        with self._lock:
            self._data.clear()

    def snapshot(self):
        with self._lock:
            return dict(self._data)

    def store(self, key, kept, upper, witnesses):
        original = frozenset(key[1])
        kept = frozenset(kept)
        witnesses = frozenset(frozenset(w) for w in witnesses)
        if not kept <= original or not len(kept) <= upper <= len(original):
            raise ValueError("Geçersiz blok çözümü veya sınırı")
        if any(not w or not w <= original or w <= kept for w in witnesses):
            raise ValueError("Geçersiz blok sertifikası")
        with self._lock:
            previous = self._data.get(key)
            if previous:
                upper = min(upper, previous.upper)
                if len(previous.kept) > len(kept):
                    kept = previous.kept
                witnesses = witnesses | previous.witnesses
                if len(kept) > upper or any(w <= kept for w in witnesses):
                    raise RuntimeError("Önbellek kanıtları çelişiyor")
            self._data[key] = BlockState(original, kept, upper, witnesses)
            self._data.move_to_end(key)
            while len(self._data) > self.capacity:
                self._data.popitem(last=False)

    def touch(self, key):
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)


def reuse_plan(key, snapshot):
    """Return exact evidence or overlapping fragments, without claiming planarity."""
    original = frozenset(key[1])
    exact = snapshot.get(key)
    if exact:
        return (
            exact,
            [exact.kept],
            exact.witnesses,
            {
                "kind": "identical",
                "matched_blocks": 1,
                "reused_certificates": len(exact.witnesses),
                "discarded_certificates": 0,
                "surviving_edges": len(exact.kept),
            },
        )
    matches = [s for s in snapshot.values() if original & s.original]
    matches.sort(
        key=lambda s: (
            -len(original & s.original),
            -len(original & s.kept),
            tuple(sorted(s.original)),
        )
    )
    fragments = []
    seen = set()
    witnesses = set()
    invalid = set()
    for state in matches:
        fragment = state.kept & original
        if fragment and fragment not in seen:
            fragments.append(fragment)
            seen.add(fragment)
        for w in state.witnesses:
            if w <= original:
                witnesses.add(w)
            else:
                invalid.add(w)
    union = frozenset().union(*fragments)
    return (
        None,
        fragments,
        frozenset(witnesses),
        {
            "kind": "overlap" if matches else "new",
            "matched_blocks": len(matches),
            "reused_certificates": len(witnesses),
            "discarded_certificates": len(invalid),
            "surviving_edges": len(union),
        },
    )


def restore_candidate(fallback, fragments, original, check, deadline, clock):
    """Validate overlapping fragments and attempt a bounded union repair."""
    best = set(fallback)
    original = frozenset(original)
    if not best <= original:
        raise ValueError("Başlangıç kenarları uyuşmuyor")
    fragments = [frozenset(f) & original for f in fragments]
    fragments.sort(key=lambda f: (-len(f), tuple(sorted(f))))
    for f in fragments:
        if clock() >= deadline:
            break
        if len(f) > len(best) and check(f)[0]:
            best = set(f)
    # Each fragment is a subgraph of a previous feasible solution, but their
    # union can contain a forbidden subdivision after a block merge.
    union = frozenset().union(*fragments)
    for e in sorted(union - best):
        if clock() >= deadline:
            break
        if check(best | {e})[0]:
            best.add(e)
    return best
