"""Block-local adaptive operator selection and soft budget allocation.

Rewards are heuristic, not a statistical confidence interval or optimality
certificate. Only the shared solver's validated incumbent and bounds count.
"""

import math


class AdaptiveController:
    def __init__(self, names, strategy="balanced", exploration=0.6):
        if strategy not in ("fast", "balanced", "exact"):
            raise ValueError("Geçersiz kontrolcü stratejisi")
        self.names = tuple(dict.fromkeys(names))
        self.strategy = strategy
        self.exploration = exploration
        self.stagnation = 0
        self.total = 0
        self.stats = {
            n: {
                "calls": 0,
                "reward": 0.0,
                "gain": 0,
                "bound_gain": 0,
                "certificates": 0,
                "requests": 0,
                "planarity_calls": 0,
                "milp_calls": 0,
                "seconds": 0.0,
                "allocated_seconds": 0.0,
                "overruns": 0,
            }
            for n in self.names
        }

    def choose(self, remaining, gap, missing, certificates):
        """Return (operator, allocated seconds, decision reason, score)."""
        if remaining <= 0 or gap <= 0 or not self.names:
            return None
        eligible = [
            n
            for n in self.names
            if not (n == "multi_exchange" and missing < 2)
            and not (
                n in ("batch", "exchange", "guided_delta", "local_ilp") and missing == 0
            )
            and not (n == "hitting_set" and certificates == 0)
        ]
        if not eligible:
            return None
        if self.strategy == "exact" and self.total == 0 and "global_ilp" in eligible:
            name, reason, score = "global_ilp", "exact_first", None
        else:
            unused = [n for n in eligible if not self.stats[n]["calls"]]
            if unused:
                name, reason, score = unused[0], "explore", None
            else:

                def value(n):
                    s = self.stats[n]
                    return s["reward"] / s["calls"] + self.exploration * math.sqrt(
                        math.log(self.total + 1) / s["calls"]
                    )

                name = max(eligible, key=value)
                reason, score = "adaptive", value(name)
        s = self.stats[name]
        # Spend more on productive operators or on escaping stagnation,
        # but preserve time for alternative operators.
        fraction = 0.22 if "ilp" not in name else 0.35
        if name == "global_ilp" and self.strategy == "exact":
            fraction = 0.70
        if s["calls"]:
            fraction += min(0.12, 0.08 * s["reward"] / s["calls"])
        if self.stagnation >= 3 and name in (
            "multi_exchange",
            "destroy_repair",
            "local_ilp",
            "global_ilp",
        ):
            fraction += 0.10
        fraction = min(0.80, fraction)
        allocated = min(remaining, max(0.005, remaining * fraction))
        return name, allocated, reason, score

    def observe(
        self,
        name,
        allocated,
        elapsed,
        gain,
        bound_gain,
        certificates,
        requests,
        planarity_calls,
        milp_calls,
    ):
        if name not in self.stats:
            raise ValueError("Bilinmeyen operatör")
        if any(
            v < 0
            for v in (
                allocated,
                elapsed,
                gain,
                bound_gain,
                certificates,
                requests,
                planarity_calls,
                milp_calls,
            )
        ):
            raise ValueError("Negatif gözlem")
        # Bound tightening and new verified witnesses have value even without
        # an immediate edge gain. Cap discovery reward to avoid rewarding spam.
        utility = gain + 0.75 * bound_gain + 0.08 * min(5, certificates)
        cost = (
            1 + elapsed / 0.05 + requests / 100 + planarity_calls / 20 + milp_calls / 2
        )
        reward = utility / cost
        s = self.stats[name]
        s["calls"] += 1
        for k, v in [
            ("reward", reward),
            ("gain", gain),
            ("bound_gain", bound_gain),
            ("certificates", certificates),
            ("requests", requests),
            ("planarity_calls", planarity_calls),
            ("milp_calls", milp_calls),
            ("seconds", elapsed),
            ("allocated_seconds", allocated),
        ]:
            s[k] += v
        s["overruns"] += int(elapsed > allocated)
        self.total += 1
        self.stagnation = 0 if gain or bound_gain else self.stagnation + 1
        return reward

    def summary(self):
        return {
            "policy": "cost_aware_ucb",
            "selections": self.total,
            "stagnation": self.stagnation,
            "operators": {
                n: dict(s, mean_reward=s["reward"] / max(1, s["calls"]))
                for n, s in self.stats.items()
            },
        }


class ContextController(AdaptiveController):
    """Block-local contextual policy; bounds and candidate validation remain external."""

    def __init__(self, names, strategy="balanced", edges=1, budget=0.0):
        super().__init__(names, strategy, exploration=0.24)
        self.edges = max(1, edges)
        self.budget = max(0.0, budget)
        self.ilp_cap = (
            self.budget * ({"fast": 0.0, "balanced": 0.20, "exact": 0.55}[strategy])
        )
        self.ilp_seconds = 0.0
        self.gate_skips = 0
        self.cooldown_skips = 0
        self.cooldown = dict.fromkeys(self.names, 0)
        self.failures = dict.fromkeys(self.names, 0)
        self.ema = dict.fromkeys(self.names, 0.0)
        self.context = {}
        # Priors from exploratory R14.04 telemetry, not fitted parameters.
        self.prior = {
            "batch": 0.30,
            "exchange": 0.16,
            "destroy_repair": 0.14,
            "hitting_set": 0.12,
            "guided_delta": 0.07,
            "multi_exchange": 0.07,
            "ldt": 0.06,
            "local_ilp": 0.02,
            "global_ilp": 0.02,
        }

    def choose(self, remaining, gap, missing, certificates):
        if remaining < 0.001 or gap <= 0 or not self.names:
            return None
        gap_ratio = gap / self.edges
        # Objective preference changes with remaining certified gap.
        self.context = {
            "gap_ratio": gap_ratio,
            "remaining_seconds": remaining,
            "certificates": certificates,
            "missing": missing,
            "bound_weight": 1.1 if gap_ratio <= 0.05 else 0.45,
            "certificate_weight": 0.12 if certificates < 3 else 0.03,
        }
        eligible = []
        for n in self.names:
            if n == "multi_exchange" and missing < 2:
                continue
            if n in ("batch", "exchange", "guided_delta", "local_ilp") and not missing:
                continue
            if n == "hitting_set" and not certificates:
                continue
            if "ilp" in n:
                s = self.stats[n]
                # A soft admission gate, not a promise of solver completion.
                floor = max(
                    0.012 if n == "local_ilp" else 0.025,
                    0.75 * s["seconds"] / max(1, s["calls"]),
                )
                if (
                    self.strategy == "fast"
                    or not certificates
                    or min(remaining, self.ilp_cap - self.ilp_seconds) < floor
                ):
                    self.gate_skips += 1
                    continue
            eligible.append(n)
        if not eligible:
            return None
        ready = [n for n in eligible if self.cooldown[n] <= self.total]
        self.cooldown_skips += len(eligible) - len(ready)
        if not ready:
            return None

        def score(n):
            s = self.stats[n]
            prior = self.prior[n]
            if self.stagnation >= 3 and n in (
                "destroy_repair",
                "multi_exchange",
                "guided_delta",
            ):
                prior += 0.15
            if gap_ratio <= 0.05 and n in ("hitting_set", "global_ilp"):
                prior += 0.12
            if self.strategy == "exact" and n == "global_ilp":
                prior += 0.20
            return (
                self.ema[n]
                + prior
                + self.exploration
                * math.sqrt(math.log(self.total + 2) / (s["calls"] + 1))
            )

        name = max(ready, key=score)
        s = self.stats[name]
        fraction = (
            0.18 if "ilp" not in name else (0.45 if self.strategy == "exact" else 0.22)
        )
        if s["calls"] and self.ema[name] > 0.1:
            fraction += 0.12
        if self.stagnation >= 3 and name in ("destroy_repair", "multi_exchange"):
            fraction += 0.10
        allocated = min(remaining, max(0.002, remaining * fraction))
        if "ilp" in name:
            floor = max(
                0.012 if name == "local_ilp" else 0.025,
                0.75 * s["seconds"] / max(1, s["calls"]),
            )
            allocated = min(
                remaining, self.ilp_cap - self.ilp_seconds, max(floor, allocated)
            )
        reason = (
            "context_explore"
            if not s["calls"]
            else (
                "stagnation_escape"
                if self.stagnation >= 3
                and name in ("destroy_repair", "multi_exchange", "guided_delta")
                else "context_adaptive"
            )
        )
        return name, allocated, reason, score(name)

    def observe(
        self,
        name,
        allocated,
        elapsed,
        gain,
        bound_gain,
        certificates,
        requests,
        planarity_calls,
        milp_calls,
    ):
        # Preserve the shared counter contract, but replace the legacy reward.
        old = self.stats[name]["reward"]
        super().observe(
            name,
            allocated,
            elapsed,
            gain,
            bound_gain,
            certificates,
            requests,
            planarity_calls,
            milp_calls,
        )
        utility = (
            gain
            + self.context.get("bound_weight", 0.75) * bound_gain
            + self.context.get("certificate_weight", 0.08) * min(3, certificates)
        )
        cost = (
            1 + elapsed / 0.025 + requests / 100 + planarity_calls / 25 + milp_calls / 2
        )
        reward = min(1.0, utility / cost)
        self.stats[name]["reward"] = old + reward
        self.ema[name] = 0.65 * self.ema[name] + 0.35 * reward
        if "ilp" in name:
            self.ilp_seconds += elapsed
        if gain or bound_gain or certificates:
            self.failures[name] = 0
        else:
            self.failures[name] += 1
            if self.failures[name] >= 2:
                self.cooldown[name] = self.total + 3
                self.failures[name] = 0
        return reward

    def summary(self):
        result = super().summary()
        result.update(
            policy="contextual_v1",
            ilp_cap_seconds=self.ilp_cap,
            ilp_seconds=self.ilp_seconds,
            ilp_gate_skips=self.gate_skips,
            cooldown_skips=self.cooldown_skips,
        )
        for n, s in result["operators"].items():
            s.update(ema_reward=self.ema[n], cooldown_until=self.cooldown[n])
        return result
