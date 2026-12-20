"""K-ADAPT: block-wise certificate-guided adaptive planar subgraph search.
Original experimental hybrid, not a reproduction or performance guarantee.
"""

import random
import time
from collections import Counter

import networkx as nx

from adaptif_kontrolcu import AdaptiveController, ContextController
from algoritma import kenar
from arastirma import delta, ldt
from artimli_optimizasyon import IncrementalCache, restore_candidate, reuse_plan
from baslangic_portfoyu import PortfolioScheduler
from blok_butcesi import allocation, prepare_budget
from coklu_kenar_degisim import multi_edge_exchange
from engel_butcesi import WitnessBudget
from engel_delta import guided_delta
from engel_hipergrafi import ConflictHypergraph
from engel_ilp import repair_region
from hitting_set import repair_with_hitting_set
from optimalite import BoundLedger, aggregate
from src.planargraf.core import bridges
from surum import ALGORITHM

try:
    from src.planargraf.native import edge_checker
except ModuleNotFoundError as exc:
    if exc.name != "rustworkx":
        raise
    edge_checker = None

_CACHE = IncrementalCache(128)


def es(g):
    return frozenset(kenar(*e) for e in g.edges)


def graph(v, e):
    g = nx.Graph()
    g.add_nodes_from(sorted(v))
    g.add_edges_from(sorted(e))
    return g


def clear_cache():
    _CACHE.clear()


def greedy_seed(b, fallback, deadline, check):
    """Budgeted version of the reference Kuratowski deletion/restoration policy.
    If interrupted before finding a planar graph, retain the feasible fallback.
    """
    work = graph(b, es(b))
    removed = []
    while time.monotonic() < deadline:
        ok, w = check(es(work), True)
        if ok:
            for e in reversed(removed):
                if time.monotonic() >= deadline:
                    break
                work.add_edge(*e)
                if not check(es(work))[0]:
                    work.remove_edge(*e)
            return set(es(work))
        choices = sorted(w, key=lambda e: (-work.degree(e[0]) - work.degree(e[1]), e))
        if not choices:
            break
        chosen = choices[0]
        for e in choices:
            if time.monotonic() >= deadline:
                break
            work.remove_edge(*e)
            ok, _ = check(es(work))
            work.add_edge(*e)
            if ok:
                chosen = e
                break
        work.remove_edge(*chosen)
        removed.append(chosen)
    return set(fallback)


def baseline_portfolio(
    b,
    incumbent,
    deadline,
    iterations,
    rng,
    check,
    bound,
    stats,
    disabled=(),
    research_oracle=None,
    policy="fixed",
):
    """Keep the best validated candidate. All search time is inside the caller's soft budget.
    Reference methods are run on this block, not independent full-graph runs.
    """
    E = set(es(b))
    best = set(incumbent)
    records = []
    names = [n for n in ("ldt", "delta", "multistart", "greedy") if n not in disabled]
    if policy not in ("fixed", "adaptive"):
        raise ValueError("Geçersiz portföy politikası")
    initial = len(best)
    scheduler = PortfolioScheduler(names, len(E), max(0.0, deadline - time.monotonic()))
    for i in range(len(names) * (2 if policy == "adaptive" else 1)):
        t = time.monotonic()
        if t >= deadline or len(best) >= bound():
            break
        if policy == "fixed":
            name = names[i]
            allocated = (deadline - t) / (len(names) - i)
            reason = "fixed"
        else:
            decision = scheduler.choose(deadline - t)
            if decision is None:
                break
            name, allocated, reason = decision
        until = min(deadline, t + allocated)
        old = len(best)
        before_calls = stats["planarity_calls"]
        before_requests = stats["oracle_requests"]
        if name == "greedy":
            candidate = greedy_seed(b, best, until, check)
        elif name in ("ldt", "delta"):
            before = stats["planarity_calls"]
            oracle = (
                (lambda h: research_oracle(h, name, until))
                if research_oracle is not None
                else None
            )
            if name == "ldt":
                h, meta = ldt(
                    b, until, max(1, min(iterations, 30)), planarity_check=oracle
                )
            else:
                h, meta = delta(
                    b,
                    until,
                    max(1, min(iterations, 60)),
                    seed=rng.randrange(2**32),
                    planarity_check=oracle,
                )
            if oracle is None:
                stats["planarity_calls"] += meta["planarity_calls"]
            else:
                stats["baseline_oracle_requests"] += meta["planarity_calls"]
            stats["baseline_planarity_calls"] += stats["planarity_calls"] - before
            candidate = set(es(h)) if set(h) == set(b) else None
        else:
            candidate = None if policy == "adaptive" else set(best)
            for _ in range(3):
                if time.monotonic() >= until:
                    break
                order = sorted(E)
                rng.shuffle(order)
                trial = set()
                for e in order:
                    if time.monotonic() >= until:
                        break
                    if check(trial | {e})[0]:
                        trial.add(e)
                if candidate is None or len(trial) > len(candidate):
                    candidate = trial
        valid = candidate is not None and candidate <= E and check(candidate)[0]
        improved = bool(valid and len(candidate) > len(best))
        if improved:
            best = set(candidate)
        elapsed = time.monotonic() - t
        gain = len(best) - old
        quality = max(0, len(candidate) - initial) if valid else 0
        # Greedy returns its fallback if interrupted; it is not a new candidate.
        if name == "greedy" and not improved:
            quality = 0
        reward = scheduler.observe(name, elapsed, allocated, quality, gain, valid)
        records.append(
            {
                "name": name,
                "valid": bool(valid),
                "kept": len(candidate) if valid else None,
                "improved": improved,
                "incumbent_kept": len(best),
                "seconds": round(elapsed, 5),
                "allocated_seconds": allocated,
                "reason": reason,
                "reward": reward,
                "gain": gain,
                "planarity_calls": stats["planarity_calls"] - before_calls,
                "oracle_requests": stats["oracle_requests"] - before_requests,
            }
        )
    return best, records


DISABLABLE = frozenset(
    {
        "memory",
        "cache",
        "incremental",
        "baselines",
        "delta",
        "multistart",
        "greedy",
        "batch",
        "exchange",
        "destroy_repair",
        "ldt",
        "local_ilp",
        "global_ilp",
        "hitting_set",
        "guided_delta",
        "multi_exchange",
    }
)


def validate_disabled(values):
    if not isinstance(values, (tuple, list, set, frozenset)) or any(
        not isinstance(x, str) or x not in DISABLABLE for x in values
    ):
        raise ValueError("disabled yalnızca bilinen bileşen adlarından oluşmalıdır.")
    return frozenset(values)


def block_checker(vertices):
    """Bind vertex labels once, without a Python scratch graph or edge diffs."""
    if edge_checker is not None:
        return edge_checker(vertices)
    return lambda edges: nx.is_planar(graph(vertices, edges))


def optimize(
    g,
    deadline,
    iterations=100,
    strategy="balanced",
    seed=42,
    reuse=True,
    disabled=(),
    warm_edges=None,
    block_budget="weighted",
    witness_policy="budgeted",
    portfolio_policy="adaptive",
    controller_policy="contextual",
    incumbent_observer=None,
):
    if strategy not in ("fast", "balanced", "exact"):
        raise ValueError("Geçersiz K-ADAPT stratejisi")
    if block_budget not in ("equal", "weighted"):
        raise ValueError("Geçersiz blok bütçe politikası")
    if witness_policy not in ("eager", "budgeted"):
        raise ValueError("Geçersiz sertifika politikası")
    if portfolio_policy not in ("fixed", "adaptive"):
        raise ValueError("Geçersiz portföy politikası")
    if controller_policy not in ("legacy", "contextual"):
        raise ValueError("Geçersiz kontrolcü politikası")
    rng = random.Random(seed)
    start = time.monotonic()
    stats = Counter()
    ops = {}
    trace = []
    reports = []
    all_kept = set()
    total_bound = 0
    baseline_total = 0
    # Opt-in research checkpoints; no work on ordinary production runs.
    observed = (
        set(es(nx.minimum_spanning_tree(g))) if incumbent_observer is not None else None
    )
    if observed is not None:
        incumbent_observer(time.monotonic() - start, "forest", frozenset(observed))

    def publish(E, F, phase):
        if observed is None:
            return
        if len(F) > len(observed.intersection(E)):
            observed.difference_update(E)
            observed.update(F)
            incumbent_observer(time.monotonic() - start, phase, frozenset(observed))

    disabled = validate_disabled(disabled)
    warm_set = frozenset(kenar(*e) for e in warm_edges) if warm_edges else frozenset()
    use_cache = reuse and "incremental" not in disabled
    snapshot = _CACHE.snapshot() if use_cache else {}
    blocks = [
        graph({v for e in b for v in e}, {kenar(*e) for e in b})
        for b in nx.biconnected_component_edges(g)
    ]
    blocks.sort(key=lambda b: (-b.number_of_edges(), sorted(b)))
    # Allocate search time only among blocks that are not already certified optimal.
    keys = [(tuple(sorted(b)), tuple(sorted(es(b)))) for b in blocks]
    schedule, classification_seconds = prepare_budget(
        blocks, keys, snapshot, block_budget, stats
    )
    pending = sum(row["weight"] for row in schedule)
    for bi, b in enumerate(blocks):
        V = set(b)
        E = es(b)
        key = keys[bi]
        conflicts = ConflictHypergraph(E)
        checkcache = {}
        blockstart = time.monotonic()
        cached, fragments, witnesses, incremental = reuse_plan(key, snapshot)
        skip_search = cached is not None and len(cached.kept) == cached.upper
        scheduling = schedule[bi]
        weight = scheduling["weight"]
        allocated = allocation(deadline - blockstart, weight, pending)
        budget_info = dict(
            scheduling, remaining_weight=pending, allocated_seconds=allocated
        )
        end = blockstart + allocated
        witness_budget = WitnessBudget(allocated)
        planar = block_checker(V)
        witness_until = end
        pending -= weight
        preplanar = scheduling["classification"] == "planar"
        ledger = BoundLedger(
            len(V),
            len(E),
            triangle_free=not any(nx.triangles(b).values()),
            bipartite=nx.is_bipartite(b),
        )
        active_source = "initial"
        hitting_records = []
        guided_records = []
        exchange_records = []
        ilp_records = []

        def remember(w, source):
            if w and conflicts.add(w, source):
                stats["certificates"] += 1

        def check(F, witness=False, source=None):
            F = frozenset(F)
            stats["oracle_requests"] += 1
            source = source or active_source
            if "memory" not in disabled:
                w = conflicts.contained(F)
                if w is not None:
                    stats["certificate_hits"] += 1
                    return False, w
            known_nonplanar = False
            if "cache" not in disabled and F in checkcache:
                ok, w = checkcache[F]
                if ok or not witness or w:
                    stats["planarity_cache_hits"] += 1
                    return ok, w
                known_nonplanar = True
            if witness_policy == "eager" and witness:
                stats["planarity_calls"] += 1
                t = time.monotonic()
                ok, c = nx.check_planarity(graph(V, F), counterexample=witness)
                w = es(c) if not ok and witness else frozenset()
                if witness:
                    stats["eager_witness_calls"] += 1
                    stats["eager_witness_seconds"] += time.monotonic() - t
            else:
                if known_nonplanar:
                    ok = False
                else:
                    stats["planarity_calls"] += 1
                    ok = planar(F)
                w = frozenset()
                if not ok and witness:
                    before = witness_budget.internal_calls
                    w = witness_budget.extract(F, min(end, witness_until), planar)
                    stats["witness_internal_calls"] += (
                        witness_budget.internal_calls - before
                    )
                    if not w:
                        stats["witness_unavailable"] += 1
            if w:
                remember(w, source)
            if len(checkcache) < 4000:
                checkcache[F] = (ok, w)
            return ok, w

        def bound():
            return ledger.conflicts(conflicts)

        def batch(F, order, until=None):
            F = set(F)
            queue = [list(order)]
            until = end if until is None else min(end, until)
            while queue and time.monotonic() < until:
                part = [e for e in queue.pop() if e not in F]
                if not part:
                    continue
                if check(F.union(part), witness_policy == "eager")[0]:
                    F.update(part)
                elif len(part) > 1:
                    mid = len(part) // 2
                    queue.extend([part[mid:], part[:mid]])
            return F

        def exact(F, until):
            # Global block relaxation only. Regional repair never updates this bound.
            ledger.feasible(len(F))
            import numpy as np
            from scipy.optimize import Bounds, LinearConstraint, milp
            from scipy.sparse import coo_matrix

            edges = sorted(E)
            n = len(edges)
            idx = {e: i for i, e in enumerate(edges)}
            lo = np.zeros(n)
            hi = np.ones(n)
            while time.monotonic() < until:
                # Valid certificate cuts and Euler edge cap (also valid in a local subproblem).
                ws = conflicts.certificates()
                rr = [0] * n
                cc = list(range(n))
                caps = [bound()]
                for i, w in enumerate(ws, 1):
                    for e in sorted(w):
                        rr.append(i)
                        cc.append(idx[e])
                    caps.append(len(w) - 1)
                rows = coo_matrix(
                    (np.ones(len(rr)), (rr, cc)), shape=(len(ws) + 1, n)
                ).tocsr()
                if time.monotonic() >= until:
                    break
                r = milp(
                    -np.ones(n),
                    integrality=np.ones(n),
                    bounds=Bounds(lo, hi),
                    constraints=LinearConstraint(rows, -np.inf, np.array(caps)),
                    options={
                        "time_limit": max(0.001, until - time.monotonic()),
                        "mip_rel_gap": 0,
                    },
                )
                stats["milp_calls"] += 1
                dual = getattr(r, "mip_dual_bound", None)
                if dual is not None and not ledger.global_dual(dual, r.status):
                    stats["ignored_global_duals"] += 1
                if r.x is None:
                    break
                cand = {e for i, e in enumerate(edges) if r.x[i] > 0.5}
                valid, w = check(cand, True)
                if valid:
                    return cand if len(cand) >= len(F) else F
                if not w:
                    break
            return F

        # Always have a valid spanning forest, even with exhausted optimization budget.
        F = set(E) if preplanar else set(es(nx.minimum_spanning_tree(b)))
        incremental["skipped_search"] = skip_search
        incremental["warm_start_gain"] = 0
        for w in sorted(witnesses, key=lambda w: (len(w), tuple(sorted(w)))):
            remember(w, "cache")
        stats["reused_certificates"] += len(witnesses)
        stats["discarded_certificates"] += incremental["discarded_certificates"]
        if cached:
            _CACHE.touch(key)
            F = set(cached.kept) if len(cached.kept) >= len(F) else F
            ledger.feasible(len(F))
            ledger.cached(cached.upper)
            stats["block_cache_hits"] += 1
            if skip_search:
                stats["optimal_blocks_reused"] += 1
        elif (fragments or warm_set) and not preplanar:
            before = len(F)
            if warm_set:
                fragments.append(warm_set & E)
            # Warm start recovery receives a small portion of this block's budget.
            now = time.monotonic()
            F = restore_candidate(
                F, fragments, E, check, now + max(0, end - now) * 0.20, time.monotonic
            )
            incremental["warm_start_gain"] = len(F) - before
            if len(F) > before:
                stats["warm_starts"] += 1
        if cached and warm_set and not skip_search:
            w_cand = warm_set & E
            if len(w_cand) > len(F) and check(w_cand)[0]:
                F = set(w_cand)
                stats["warm_starts"] += 1
        # Identical proven-optimal blocks require no new search/oracle request.
        # The final assembled graph still gets an independent planarity check.
        if skip_search:
            ok = len(F) == len(E)
            w = frozenset()
        elif preplanar:
            ok = True
            w = frozenset()
        elif scheduling["classification"] == "nonplanar":
            ok = False
            w = frozenset()
            if "cache" not in disabled:
                checkcache[E] = (False, w)
        else:
            ok, w = check(E, False)
        baseline_records = []
        if ok:
            F = set(E)
            ledger.planar_original()
        elif (
            "baselines" not in disabled and len(F) < bound() and time.monotonic() < end
        ):
            now = time.monotonic()
            # Reserve the remaining 55% for the shared adaptive search.
            active_source = "baseline"

            def research_oracle(h, name, until):
                return check(es(h), False, source="baseline_" + name)

            witness_until = now + max(0, end - now) * 0.45
            F, baseline_records = baseline_portfolio(
                b,
                F,
                witness_until,
                iterations,
                rng,
                check,
                bound,
                stats,
                disabled,
                research_oracle,
                policy=portfolio_policy,
            )
            witness_until = end
            active_source = "initial"

        # Repair interrupted portfolio starts and warm fragments before exposing them.
        def reconnect(edges):
            edges.update(bridges(V, edges, key[1]))

        if not preplanar:
            reconnect(F)
        publish(E, F, "baseline")
        # Learn the original witness after acquiring a feasible baseline, not before.
        if not ok and not skip_search and time.monotonic() < end:
            check(E, True)
        ledger.feasible(len(F))
        baseline_kept = len(F)
        baseline_total += baseline_kept
        if not ok and len(F) < bound() and time.monotonic() < end:
            # Conflict-guided deletion then batch completion; every saved witness is an original subgraph.
            cand = set(E)
            now = time.monotonic()
            init_until = now + max(0, end - now) * 0.20
            witness_until = init_until
            while time.monotonic() < init_until:
                ok, w = check(cand, True)
                if ok:
                    if len(cand) > len(F):
                        F = cand
                    break
                if not w:
                    break
                heat = conflicts.heat()
                e = max(w, key=lambda e: (heat[e], b.degree(e[0]) + b.degree(e[1]), e))
                cand.remove(e)
            heat = conflicts.heat()
            F = batch(F, sorted(E - F, key=lambda e: (heat[e], e)), init_until)
        ledger.feasible(len(F))
        publish(E, F, "initial_repair")
        best = set(F)
        current = set(F)
        names = [
            "hitting_set",
            "guided_delta",
            "multi_exchange",
            "batch",
            "exchange",
            "destroy_repair",
            "ldt",
            "local_ilp",
            "global_ilp",
        ]
        names = [
            n
            for n in names
            if n not in disabled and (strategy != "fast" or "ilp" not in n)
        ]
        controller = (
            ContextController(names, strategy, len(E), max(0.0, end - time.monotonic()))
            if controller_policy == "contextual"
            else AdaptiveController(names, strategy)
        )
        for _i in range(max(0, iterations)):
            t = time.monotonic()
            old = len(best)
            old_bound = bound()
            base = set(current)
            missing = sorted(E - base)
            decision = controller.choose(
                end - t, old_bound - old, len(E - best), len(conflicts)
            )
            if decision is None:
                break
            name, allocated, selection_reason, score = decision
            until = min(end, t + allocated)
            witness_until = until
            active_source = name
            old_certs = len(conflicts)
            old_requests = stats["oracle_requests"]
            old_calls = stats["planarity_calls"]
            old_milp = stats["milp_calls"]
            rng.shuffle(missing)
            if name == "hitting_set":
                cand, lower, records = repair_with_hitting_set(
                    conflicts, E, best, until, check, exact=strategy != "fast"
                )
                ledger.hitting_set(lower)
                stats["hitting_set_rounds"] += len(records)
                stats["hitting_set_states"] += sum(r["states"] for r in records)
                if len(hitting_records) < 100:
                    hitting_records.extend(records[: 100 - len(hitting_records)])
            elif name == "guided_delta":
                before = stats["planarity_calls"]
                cand, meta = guided_delta(
                    E, best, conflicts, until, check, rng, bound=bound
                )
                meta["planarity_calls"] = stats["planarity_calls"] - before
                stats["guided_delta_requests"] += meta["requests"]
                stats["guided_delta_planarity_calls"] += meta["planarity_calls"]
                stats["guided_delta_conflict_splits"] += meta["conflict_splits"]
                stats["guided_delta_restarts"] += meta["restarts"]
                if len(guided_records) < 100:
                    guided_records.append(meta)
            elif name == "multi_exchange":
                before = stats["planarity_calls"]
                cand, meta = multi_edge_exchange(
                    E, best, conflicts, until, check, rng, bound=bound
                )
                meta["planarity_calls"] = stats["planarity_calls"] - before
                stats["multi_exchange_requests"] += meta["requests"]
                stats["multi_exchange_planarity_calls"] += meta["planarity_calls"]
                stats["multi_exchange_branches"] += meta["branches"]
                stats["multi_exchange_improvements"] += meta["improvements"]
                if len(exchange_records) < 100:
                    exchange_records.append(meta)
            elif name == "batch":
                cand = batch(base, missing, until)
            elif name == "exchange":
                cand = set(base)
                if missing and time.monotonic() < until:
                    e = missing[0]
                    cand.add(e)
                    ok, w = check(cand, True)
                    if not ok:
                        if not w - {e}:
                            cand = set(base)
                        else:
                            heat = conflicts.heat()
                            cand.remove(max(w - {e}, key=lambda x: (heat[x], x)))
                            if not check(cand)[0]:
                                cand = set(base)
                    cand = batch(cand, missing[1:] + sorted(E - cand), until)
            elif name == "destroy_repair":
                cand = base - set(
                    rng.sample(sorted(base), min(len(base), max(1, len(base) // 8)))
                )
                cand = batch(cand, missing + sorted(E - cand), until)
            elif name == "ldt":
                before = stats["planarity_calls"]
                h, meta = ldt(
                    b,
                    until,
                    min(20, iterations),
                    planarity_check=lambda h: check(
                        es(h), witness_policy == "eager" and time.monotonic() < until
                    ),
                )
                cand = set(es(h))
                stats["ldt_oracle_requests"] += meta["planarity_calls"]
                stats["ldt_planarity_calls"] += stats["planarity_calls"] - before
            elif name == "local_ilp":
                before = stats["planarity_calls"]
                cand, meta = repair_region(
                    E,
                    best,
                    conflicts,
                    until,
                    check,
                    bound(),
                    offset=controller.stats[name]["calls"],
                )
                meta["planarity_calls"] = stats["planarity_calls"] - before
                stats["milp_calls"] += meta["milp_calls"]
                stats["local_ilp_calls"] += meta["milp_calls"]
                stats["local_ilp_requests"] += meta["requests"]
                stats["local_ilp_planarity_calls"] += meta["planarity_calls"]
                if len(ilp_records) < 100:
                    ilp_records.append(meta)
            else:
                cand = exact(best, until)
            if not check(cand)[0]:
                stats["rejected_candidates"] += 1
                cand = base
            cand = set(cand)
            reconnect(cand)
            if len(cand) >= len(current) or (
                name == "destroy_repair" and len(cand) >= len(best) - 2
            ):
                current = set(cand)
            if len(cand) > len(best):
                best = set(cand)
                publish(E, best, name)
            ledger.feasible(len(best))
            new_bound = bound()
            dt = time.monotonic() - t
            gain = len(best) - old
            bound_gain = max(0, old_bound - new_bound)
            new_certs = len(conflicts) - old_certs
            requests = stats["oracle_requests"] - old_requests
            calls = stats["planarity_calls"] - old_calls
            milps = stats["milp_calls"] - old_milp
            reward = controller.observe(
                name, allocated, dt, gain, bound_gain, new_certs, requests, calls, milps
            )
            rec = ops.setdefault(
                name,
                {
                    "calls": 0,
                    "gain": 0,
                    "seconds": 0.0,
                    "bound_gain": 0,
                    "certificates": 0,
                    "requests": 0,
                    "planarity_calls": 0,
                    "milp_calls": 0,
                    "reward": 0.0,
                    "allocated_seconds": 0.0,
                    "overruns": 0,
                },
            )
            for k, v in [
                ("calls", 1),
                ("gain", gain),
                ("seconds", dt),
                ("bound_gain", bound_gain),
                ("certificates", new_certs),
                ("requests", requests),
                ("planarity_calls", calls),
                ("milp_calls", milps),
                ("reward", reward),
                ("allocated_seconds", allocated),
                ("overruns", int(dt > allocated)),
            ]:
                rec[k] += v
            if len(trace) < 300:
                trace.append(
                    {
                        "block": bi + 1,
                        "operator": name,
                        "kept": len(best),
                        "upper": new_bound,
                        "gain": gain,
                        "seconds": round(time.monotonic() - start, 5),
                        "selection_reason": selection_reason,
                        "selection_score": score,
                        "allocated_seconds": allocated,
                        "elapsed_seconds": dt,
                        "reward": reward,
                        "bound_gain": bound_gain,
                        "new_certificates": new_certs,
                        "oracle_requests": requests,
                        "planarity_calls": calls,
                        "milp_calls": milps,
                    }
                )
        # Keep a maximal feasible result when budget permits; no optimum claim without valid bound.
        active_source = "completion"
        witness_until = end
        best = batch(best, sorted(E - best))
        ledger.feasible(len(best))
        ub = bound()
        if len(best) > ub:
            raise RuntimeError("Tutarsız üst sınır")
        publish(E, best, "block_completion")
        all_kept.update(best)
        total_bound += ub
        budget_info["elapsed_seconds"] = time.monotonic() - blockstart
        budget_info["overrun_seconds"] = max(
            0.0, budget_info["elapsed_seconds"] - allocated
        )
        reports.append(
            {
                "witness_budget": witness_budget.summary(),
                "budget": budget_info,
                "block": bi + 1,
                "nodes": len(V),
                "edges": len(E),
                "kept": len(best),
                "upper": ub,
                "certificates": len(conflicts),
                "conflict_hypergraph": conflicts.summary(),
                "hitting_set": hitting_records,
                "guided_delta": guided_records,
                "multi_exchange": exchange_records,
                "local_ilp": ilp_records,
                "controller": controller.summary(),
                "optimality": ledger.summary(),
                "cache_hit": bool(cached),
                "incremental": incremental,
                "baseline_kept": baseline_kept,
                "baseline_candidates": baseline_records,
                "heatmap": [[list(e), c] for e, c in conflicts.heat().most_common(12)],
            }
        )
        if use_cache:
            _CACHE.store(key, best, ub, conflicts.certificates())
    h = graph(g, all_kept)
    stats["planarity_calls"] += 1
    if not nx.check_planarity(h)[0] or nx.number_connected_components(
        h
    ) != nx.number_connected_components(g):
        raise RuntimeError("Blok birleşimi geçersiz")
    if incumbent_observer is not None:
        if observed != all_kept and len(observed) != len(all_kept):
            raise RuntimeError("Tutarsız anytime sonucu")
        incumbent_observer(time.monotonic() - start, "final", frozenset(all_kept))
    proof = aggregate([b["optimality"] for b in reports])
    if proof["lower_bound"] != len(all_kept) or proof["upper_bound"] != total_bound:
        raise RuntimeError("Tutarsız blok sınır toplamı")
    return h, {
        "algorithm": ALGORITHM,
        "controller_policy": controller_policy,
        "portfolio_policy": portfolio_policy,
        "witness_policy": witness_policy,
        "block_budget": {
            "policy": block_budget,
            "classification_seconds": classification_seconds,
            "preclassified_planar": sum(
                x["classification"] == "planar" for x in schedule
            ),
            "preclassified_nonplanar": sum(
                x["classification"] == "nonplanar" for x in schedule
            ),
            "cached_optimal": sum(
                x["classification"] == "cached_optimal" for x in schedule
            ),
        },
        "optimality": proof,
        "strategy": strategy,
        "seed": seed,
        "upper_bound": total_bound,
        "lower_bound": len(all_kept),
        "baseline_lower_bound": baseline_total,
        "baseline_gain": len(all_kept) - baseline_total,
        "optimal": len(all_kept) == total_bound,
        "gap_edges": total_bound - len(all_kept),
        "blocks": reports,
        "incremental": {
            "enabled": use_cache,
            "snapshot_blocks": len(snapshot),
            "identical_blocks": sum(
                b["incremental"]["kind"] == "identical" for b in reports
            ),
            "overlap_blocks": sum(
                b["incremental"]["kind"] == "overlap" for b in reports
            ),
            "new_blocks": sum(b["incremental"]["kind"] == "new" for b in reports),
            "skipped_optimal_blocks": sum(
                b["incremental"]["skipped_search"] for b in reports
            ),
        },
        "operators": ops,
        "trace": trace,
        "counters": dict(stats),
        "optimization_seconds": round(time.monotonic() - start, 5),
        "budget_exceeded": time.monotonic() > deadline,
        "note": "Soft deadline; final trace and drawing are separate. Global bound is sum of valid block bounds.",
    }
