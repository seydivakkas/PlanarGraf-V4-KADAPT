"""Bağımsız araştırma uygulamaları. Kaynak ve sınırlamalar: ARASTIRMA.md."""

import heapq
import itertools as it
import math
import random
import time

import networkx as nx

from algoritma import geometrik_kontrol, kenar


def tamamla(g, h, deadline=None, check=nx.check_planarity):
    """Maximality is attempted only while the soft search budget remains."""
    for e in sorted(kenar(*e) for e in g.edges):
        if deadline is not None and time.monotonic() >= deadline:
            break
        if not h.has_edge(*e):
            h.add_edge(*e)
            if not check(h)[0]:
                h.remove_edge(*e)
    return h


def ldt(g, deadline, limit, planarity_check=None):
    """ESA 2024 §4 LDT Phase I/II, deterministic forest construction."""
    h = nx.Graph()
    h.add_nodes_from(g)
    rounds = 0
    checks = 0
    planarity_calls = 0

    def check(graph):
        nonlocal planarity_calls
        planarity_calls += 1
        return (planarity_check or nx.check_planarity)(graph)

    triangles = []
    diamonds = []
    for a, b in sorted(kenar(*e) for e in g.edges):
        if time.monotonic() >= deadline:
            break
        common = sorted(set(g[a]) & set(g[b]))
        triangles.extend((a, b, c) for c in common if b < c)
        for c, d in it.combinations(common, 2):
            if time.monotonic() >= deadline:
                break
            diamonds.append(
                (a, b, c, d)
            )  # bases, tips; extra edge between tips ignored

    def te(t):
        return list(it.combinations(t, 2))

    def de(d):
        a, b, c, e = d
        return [(a, b), (a, c), (b, c), (a, e), (b, e)]

    def comps(graph):
        return {v: i for i, c in enumerate(nx.connected_components(graph)) for v in c}

    def distinct(c, vs):
        return len({c[v] for v in vs}) == len(vs)

    exhausted = False
    while rounds < limit and time.monotonic() < deadline:
        c = comps(h)
        tri = next((t for t in triangles if distinct(c, t)), None)
        if tri:
            h.add_edges_from(te(tri))
            rounds += 1
            continue
        forest = nx.Graph()
        forest.add_nodes_from(g)
        moves = []
        for block in nx.biconnected_components(h):
            b = sorted(block)
            sub = h.subgraph(b)
            if len(b) == 3:
                a, x, y = b
                forest.add_edges_from([(a, x), (a, y)])
                moves.extend([((a, x), te(b)), ((a, y), te(b))])
            elif len(b) == 4 and sub.number_of_edges() == 5:
                a, x = sorted(v for v in b if sub.degree(v) == 3)
                tips = sorted(set(b) - {a, x})
                forest.add_edge(a, x)
                for t in tips:
                    forest.add_edge(a, t)
                    moves.append(((a, t), [(a, t), (x, t)]))
            else:
                raise RuntimeError("LDT dt-yapı değişmezi bozuldu")
        improvement = False
        for e, remove in moves:
            if time.monotonic() >= deadline:
                break
            forest.remove_edge(*e)
            c = comps(forest)
            forest.add_edge(*e)
            for d in diamonds:
                checks += 1
                if checks % 128 == 0 and time.monotonic() >= deadline:
                    break
                if distinct(c, d):
                    h.remove_edges_from(remove)
                    h.add_edges_from(de(d))
                    improvement = True
                    rounds += 1
                    break
            if improvement:
                break
        if not improvement:
            exhausted = time.monotonic() < deadline
            break
    # Phase II: connect components without cycles; preserve all vertices.
    c = nx.utils.UnionFind(g)
    for a, b in h.edges:
        c.union(a, b)
    for a, b in sorted(kenar(*e) for e in g.edges):
        if c[a] != c[b]:
            h.add_edge(a, b)
            c.union(a, b)
    raw = h.number_of_edges()
    tamamla(g, h, deadline, check)
    # Mandatory final validation is outside the soft search deadline.
    if not check(h)[0]:
        raise RuntimeError("LDT geçersiz graf üretti")
    return h, {
        "algorithm": "LDT+ (ESA 2024)",
        "iterations": rounds,
        "candidate_checks": checks,
        "planarity_calls": planarity_calls,
        "planarity_count_kind": "oracle_requests"
        if planarity_check is not None
        else "networkx_calls",
        "raw_edges": raw,
        "converged": exhausted,
        "budget_exceeded": time.monotonic() > deadline,
        "note": "LDT Phase I/II + budget-aware maximality; final validation is mandatory.",
    }


def delta(g, deadline, limit, seed=42, planarity_check=None):
    """MPS specialization of ΔSearch §3: monotone additions, split failed groups.
    Starts empty (equivalent to deleting all edges from a nonplanar input).
    Priority inherited from parent reward; multi-start deterministic shuffled orders.
    """
    es = sorted(kenar(*e) for e in g.edges)
    rng = random.Random(seed)
    best = nx.minimum_spanning_tree(g)
    tests = 0
    starts = 0
    trace = []
    planarity_calls = 0

    def check(graph):
        nonlocal planarity_calls
        planarity_calls += 1
        return (planarity_check or nx.check_planarity)(graph)

    while tests < limit and time.monotonic() < deadline:
        h = nx.Graph()
        h.add_nodes_from(g)
        order = es.copy()
        if starts:
            rng.shuffle(order)
        starts += 1
        q = []
        serial = it.count()
        if order:
            heapq.heappush(q, (-len(order), next(serial), order))
        while q and tests < limit and time.monotonic() < deadline:
            _, _, group = heapq.heappop(q)
            h.add_edges_from(group)
            tests += 1
            ok = check(h)[0]
            if len(trace) < 50:
                trace.append({"size": len(group), "accepted": ok})
            if not ok:
                h.remove_edges_from(group)
                if len(group) > 1:
                    mid = len(group) // 2
                    for part in (group[:mid], group[mid:]):
                        heapq.heappush(q, (-len(group), next(serial), part))
        if h.number_of_edges() > best.number_of_edges():
            best = h
        if not es or best.number_of_edges() == len(es):
            break
    raw = best.number_of_edges()
    tamamla(g, best, deadline, check)
    if not check(best)[0]:
        raise RuntimeError("Delta geçersiz graf üretti")
    return best, {
        "algorithm": "ΔSearch MPS (2026)",
        "iterations": tests,
        "planarity_calls": planarity_calls,
        "planarity_count_kind": "oracle_requests"
        if planarity_check is not None
        else "networkx_calls",
        "starts": starts,
        "raw_edges": raw,
        "trace": trace,
        "budget_exceeded": time.monotonic() > deadline,
        "note": "Independent monotone specialization with budget-aware completion; final validation is mandatory.",
    }


def balancers(g, initial, weights, method, deadline, iterations):
    """Pupyrev-inspired softmax barycentric weights; finite-difference L-BFGS-B.
    Uses original geometry validation after integer quantization. Not the author's code.
    """
    from statistics import mean

    import numpy as np
    from networkx.algorithms.planar_drawing import triangulate_embedding
    from scipy.optimize import minimize

    if len(g) < 3 or not g.edges or time.monotonic() >= deadline:
        return initial, {
            "method": method,
            "evaluations": 0,
            "before": None,
            "after": None,
            "note": "Small graph or exhausted budget; initial layout retained.",
        }
    _, emb = nx.check_planarity(g)
    aug, outer = triangulate_embedding(emb, fully_triangulate=True)
    vs = list(aug)
    ids = {v: i for i, v in enumerate(vs)}
    fixed = [ids[v] for v in outer]
    free = [i for i in range(len(vs)) if i not in fixed]
    fi = {v: i for i, v in enumerate(free)}
    if len(fixed) != 3 or not free:
        return initial, {
            "method": method,
            "evaluations": 0,
            "before": None,
            "after": None,
            "note": "No interior vertices.",
        }
    ng = [[ids[u] for u in aug.neighbors_cw_order(vs[i])] for i in free]
    sizes = np.cumsum([0] + list(map(len, ng)))
    boundary = np.array([[0.0, 0.0], [1.0, 0.0], [0.5, math.sqrt(3) / 2]])
    edgeidx = np.array([(ids[u], ids[v]) for u, v in g.edges])
    faces = []
    seen = set()
    for u, v in aug.edges:
        if (u, v) not in seen:
            face = aug.traverse_face(u, v, seen)
            if set(face) != set(outer) and len(face) == 3:
                faces.append([ids[x] for x in face])

    def coords(theta):
        A = np.eye(len(free))
        rhs = np.zeros((len(free), 2))
        p = np.zeros((len(vs), 2))
        p[fixed] = boundary
        for k, neighbors in enumerate(ng):
            t = theta[sizes[k] : sizes[k + 1]]
            w = np.exp(t - t.max())
            w /= w.sum()
            for j, a in zip(neighbors, w, strict=False):
                if j in fi:
                    A[k, fi[j]] -= a
                else:
                    rhs[k] += a * p[j]
        p[free] = np.linalg.solve(A, rhs)
        return p

    def metrics(p):
        d = p[edgeidx[:, 0]] - p[edgeidx[:, 1]]
        lengths = np.linalg.norm(d, axis=1)
        avg = max(1e-12, float(lengths.mean()))
        edge = 1 / (1 + float(np.abs(lengths - avg).mean()) / avg)
        angles = []
        for v in g:
            i = ids[v]
            ang = sorted(math.atan2(*(p[ids[u]] - p[i])[::-1]) for u in g[v])
            if len(ang) > 1:
                angles.append(
                    min(
                        (ang[(j + 1) % len(ang)] - a) % (2 * math.pi)
                        for j, a in enumerate(ang)
                    )
                    / (2 * math.pi / len(ang))
                )
        areas = []
        for a, b, c in faces:
            x = p[b] - p[a]
            y = p[c] - p[a]
            areas.append(abs(x[0] * y[1] - x[1] * y[0]) / 2)
        if len(areas) > 1 and sum(areas) > 0:
            shares = np.array(areas) / sum(areas)
            face = 1 - float(np.linalg.norm(shares - 1 / len(areas))) / math.sqrt(
                1 - 1 / len(areas)
            )
        else:
            face = 1.0
        distances = np.linalg.norm(p[:, None, :] - p[None, :, :], axis=2)
        np.fill_diagonal(distances, np.inf)
        near = distances.min(axis=1)
        spacing = 1 / (1 + float(near.std()) / max(1e-12, float(near.mean())))
        w, h = np.ptp(p, axis=0)
        aspect = min(w, h) / max(w, h, 1e-12)
        return np.array([spacing, edge, face, mean(angles) if angles else 1.0, aspect])

    ws = np.asarray(weights, float)
    ws = ws if ws.sum() > 0 else np.ones(5)
    ws /= ws.sum()
    # baseline evaluated in comparable coordinates; face areas use augmented faces only for barycentric layouts
    best = initial
    best_score = None
    best_metrics = None
    evaluations = 0
    zero = np.zeros(sizes[-1])
    try:
        basepos = coords(zero)
    except np.linalg.LinAlgError:
        return initial, {
            "method": method,
            "evaluations": 0,
            "before": None,
            "after": None,
            "note": "Tekil sistem, ilk çizim korundu.",
        }
    base = metrics(basepos)
    best_score = float(base @ ws)

    def quant(p):
        return {v: tuple(int(round(float(x) * 1000000)) for x in p[ids[v]]) for v in g}

    q = quant(basepos)
    if geometrik_kontrol(g, q):
        return initial, {
            "method": method,
            "evaluations": 0,
            "before": None,
            "after": None,
            "note": "Barycentric quantization invalid; initial layout retained.",
        }
    best = q
    best_metrics = base
    # Candidate selection uses aggregate weights; each individual method also tracks its own objective.
    selected = [method] if method != "balancer_hybrid" else ["angle", "edge", "face"]
    for target in selected:
        if time.monotonic() >= deadline:
            break
        k = {"angle": 3, "edge": 1, "face": 2}[target]
        own_best = float(base[k])
        own_pos = basepos
        own_metrics = base

        def fun(theta):
            nonlocal evaluations, own_best, own_pos, own_metrics
            if time.monotonic() >= deadline:
                raise TimeoutError
            p = coords(theta)
            m = metrics(p)
            evaluations += 1
            if m[k] > own_best:
                own_best = float(m[k])
                own_pos = p
                own_metrics = m
            return -float(m[k])

        try:
            minimize(
                fun,
                zero,
                method="L-BFGS-B",
                bounds=[(-4, 4)] * len(zero),
                options={
                    "maxiter": min(iterations, 30),
                    "maxfun": max(200, min(3000, len(zero) * 10)),
                },
            )
        except (TimeoutError, np.linalg.LinAlgError):
            pass
        q = quant(own_pos)
        s = float(own_metrics @ ws)
        if not geometrik_kontrol(g, q) and (
            method != "balancer_hybrid" or s >= best_score
        ):
            best = q
            best_score = s
            best_metrics = own_metrics
    return best, {
        "method": method,
        "evaluations": evaluations,
        "before": dict(
            zip(
                ["spacing", "edge", "face", "angle", "aspect"],
                map(float, base),
                strict=False,
            )
        ),
        "after": dict(
            zip(
                ["spacing", "edge", "face", "angle", "aspect"],
                map(float, best_metrics),
                strict=False,
            )
        ),
        "note": "Independent softmax barycentric balancers; numerical gradients, augmented triangular faces, integer validation.",
    }
