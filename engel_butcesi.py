"""Interruptible certificate extraction for a known nonplanar simple graph.

Only completed edge-minimal nonplanar graphs are returned. Partial work is
never a certificate. Deadlines are cooperative between boolean oracle calls.
"""

import time


class WitnessBudget:
    def __init__(self, allocated, fraction=0.25, clock=time.monotonic):
        self.clock = clock
        self.allowance = max(0.0, allocated * fraction)
        self.seconds = 0.0
        self.requests = 0
        self.attempts = 0
        self.completed = 0
        self.deferred = 0
        self.interrupted = 0
        self.internal_calls = 0

    def extract(self, edges, deadline, planar):
        """Input must already be known nonplanar; planar(F) is a real boolean oracle."""
        self.requests += 1
        start = self.clock()
        until = min(deadline, start + max(0.0, self.allowance - self.seconds))
        if until - start < 0.001:
            self.deferred += 1
            return frozenset()
        self.attempts += 1
        work = set(edges)

        def remove_if_nonplanar(part):
            if self.clock() >= until:
                return False
            trial = work - set(part)
            self.internal_calls += 1
            if not planar(trial):
                work.difference_update(part)
            return True

        try:
            # Coarse pruning cheaply shrinks large candidates. Every retained
            # intermediate is still nonplanar; none is published as a witness.
            if len(work) > 30:
                order = sorted(work)
                size = max(2, len(order) // 8)
                for i in range(0, len(order), size):
                    if not remove_if_nonplanar(order[i : i + size]):
                        self.interrupted += 1
                        return frozenset()
            # One full pass proves edge-minimality: a deletion that was planar
            # stays planar under any subsequent edge deletions.
            for e in sorted(work):
                if not remove_if_nonplanar([e]):
                    self.interrupted += 1
                    return frozenset()
            self.completed += 1
            return frozenset(work)
        finally:
            self.seconds += self.clock() - start

    def summary(self):
        return {
            "allowance_seconds": self.allowance,
            "seconds": self.seconds,
            "requests": self.requests,
            "attempts": self.attempts,
            "completed": self.completed,
            "deferred": self.deferred,
            "interrupted": self.interrupted,
            "internal_calls": self.internal_calls,
        }
