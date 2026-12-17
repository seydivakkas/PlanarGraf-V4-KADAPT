"""R15.05 local certificates for R15.04 exchanges on simple undirected graphs."""

from time import monotonic_ns
from itertools import combinations
import networkx as nx
from kadapt_v3_anytime import edges, Snapshot, solve_anytime


def arcs(w):
    return zip(w, w[1:] + w[:1])


def index(embedding):
    seen = set()
    side = {}
    for u, v in embedding.edges:
        if (u, v) not in seen:
            face = tuple(embedding.traverse_face(u, v, seen))
            for a in arcs(face):
                side[a] = face
    return side


def merge(w, u):
    i = w.index(u)
    return w[i + 1 :] + w[:i]


def split(w, e):
    i, j = sorted(map(w.index, e))
    return w[i : j + 1], w[j:] + w[: i + 1]


def certificate(left, right, cut, pair):
    """Splice two oriented disks. Only certify noncrossing chords of a simple disk."""
    u, v = cut
    if len(set(left)) != len(left) or len(set(right)) != len(right):
        return None
    w = merge(left, u) + merge(right, v)
    if len(set(w)) != len(w):
        return None
    a, b = split(w, pair[0])
    x, y = pair[1]
    for region, other in ((a, b), (b, a)):
        if x in region and y in region:
            return (other, *split(region, pair[1]))
    return None


def candidates(side, missing, stop):
    for u, v in sorted(side):
        if stop():
            return
        if u >= v:
            continue
        a, b = side[u, v], side[v, u]
        if a is b:
            continue
        region = set(a).union(b)
        choices = [e for e in missing if e[0] in region and e[1] in region]
        for pair in combinations(choices, 2):
            if stop():
                return
            yield (u, v), pair, a, b


def refine_incremental(
    g, h, start, deadline, *, cap=32, observer=None, cancelled=lambda: False, full=False, oracle=None, clock=monotonic_ns, allow_recheck=None
):
    """full=True rechecks every proposal, retaining identical face order for comparison."""
    if type(cap) != int or cap < 0:
        raise ValueError("Invalid budget")
    stats = dict(full_checks=0, local=0, attempts=0, copies=0)
    trace = []

    def stop():
        return cancelled() or clock() >= deadline

    if not cap or stop():
        return h, trace, stats
    kept = edges(h)
    source = edges(g)
    if not kept <= source or set(g) != set(h):
        raise ValueError("Invalid incumbent")
    ok, emb = (oracle or nx.check_planarity)(h)
    stats["full_checks"] = 1
    if not ok:
        raise ValueError("Nonplanar incumbent")
    side = index(emb)
    # Keep one private working graph. Failed attempts are undone in place.
    work = None
    while stats["attempts"] < cap - 1 and not stop():
        for cut, pair, a, b in candidates(side, sorted(source - kept), stop):
            if stats["attempts"] >= cap - 1:
                break
            stats["attempts"] += 1
            patch = certificate(a, b, cut, pair)
            if work is None:
                work = h.copy()
                stats["copies"] = 1
            work.remove_edge(*cut)
            work.add_edges_from(pair)
            if full or patch is None:
                if allow_recheck is not None and not allow_recheck():
                    work.remove_edges_from(pair)
                    work.add_edge(*cut)
                    return work, trace, stats
                stats["full_checks"] += 1
                ok, emb = (oracle or nx.check_planarity)(work)
                if not ok:
                    work.remove_edges_from(pair)
                    work.add_edge(*cut)
                    if patch is not None:
                        raise RuntimeError("Invalid local certificate")
                    continue
            else:
                stats["local"] += 1
            if stop():
                work.remove_edges_from(pair)
                work.add_edge(*cut)
                return work, trace, stats
            if patch is None:
                side = index(emb)
            else:
                del side[cut]
                del side[cut[::-1]]
                for face in patch:
                    for arc in arcs(face):
                        side[arc] = face
            kept = (kept - {cut}).union(pair)
            snap = Snapshot(clock() - start, "incremental", kept)
            trace.append(snap)
            if observer is not None and observer(snap) is False:
                return work, trace, stats
            break
        else:
            break
    return work if work is not None else h, trace, stats


def solve_incremental(
    g, budget_ns, *, seed=0, reserve=0.2, observer=None, cancelled=lambda: False
):
    if not 0 <= reserve <= 1 or type(budget_ns) != int or budget_ns < 0:
        raise ValueError("Invalid time budget")
    start = monotonic_ns()
    history = []
    stopped = False

    def publish(s):
        nonlocal stopped
        snap = Snapshot(monotonic_ns() - start, s.phase, s.edges)
        history.append(snap)
        stopped = observer is not None and observer(snap) is False
        return not stopped

    h, _ = solve_anytime(
        g,
        int(budget_ns * (1 - reserve)),
        seed=seed,
        observer=publish,
        cancelled=cancelled,
    )
    h, _, stats = refine_incremental(
        g,
        h,
        start,
        start + budget_ns,
        observer=publish,
        cancelled=lambda: stopped or cancelled(),
    )
    return h, tuple(history), stats
