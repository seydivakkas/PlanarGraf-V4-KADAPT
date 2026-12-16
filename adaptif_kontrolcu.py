"""Block-local adaptive operator selection and soft budget allocation.

Rewards are heuristic, not a statistical confidence interval or optimality
certificate. Only the shared solver's validated incumbent and bounds count.
"""
import math


class AdaptiveController:
    def __init__(self, names, strategy='balanced', exploration=0.6):
        if strategy not in ('fast','balanced','exact'):
            raise ValueError('Geçersiz kontrolcü stratejisi')
        self.names = tuple(dict.fromkeys(names))
        self.strategy = strategy
        self.exploration = exploration
        self.stagnation = 0
        self.total = 0
        self.stats = {n: {'calls':0, 'reward':0., 'gain':0,
                          'bound_gain':0, 'certificates':0, 'requests':0,
                          'planarity_calls':0, 'milp_calls':0, 'seconds':0.,
                          'allocated_seconds':0., 'overruns':0} for n in self.names}

    def choose(self, remaining, gap, missing, certificates):
        """Return (operator, allocated seconds, decision reason, score)."""
        if remaining <= 0 or gap <= 0 or not self.names:
            return None
        eligible = [n for n in self.names
                    if not (n == 'multi_exchange' and missing < 2)
                    and not (n in ('batch','exchange','guided_delta','local_ilp')
                             and missing == 0)
                    and not (n == 'hitting_set' and certificates == 0)]
        if not eligible:
            return None
        if self.strategy == 'exact' and self.total == 0 and 'global_ilp' in eligible:
            name, reason, score = 'global_ilp', 'exact_first', None
        else:
            unused = [n for n in eligible if not self.stats[n]['calls']]
            if unused:
                name, reason, score = unused[0], 'explore', None
            else:
                def value(n):
                    s = self.stats[n]
                    return s['reward']/s['calls'] + self.exploration*math.sqrt(
                        math.log(self.total+1)/s['calls'])
                name = max(eligible, key=value)
                reason, score = 'adaptive', value(name)
        s = self.stats[name]
        # Spend more on productive operators or on escaping stagnation,
        # but preserve time for alternative operators.
        fraction = .22 if 'ilp' not in name else .35
        if name == 'global_ilp' and self.strategy == 'exact':
            fraction = .70
        if s['calls']:
            fraction += min(.12, .08*s['reward']/s['calls'])
        if self.stagnation >= 3 and name in ('multi_exchange','destroy_repair','local_ilp','global_ilp'):
            fraction += .10
        fraction = min(.80, fraction)
        allocated = min(remaining, max(.005, remaining*fraction))
        return name, allocated, reason, score

    def observe(self, name, allocated, elapsed, gain, bound_gain, certificates,
                requests, planarity_calls, milp_calls):
        if name not in self.stats:
            raise ValueError('Bilinmeyen operatör')
        if any(v < 0 for v in (allocated, elapsed, gain, bound_gain, certificates,
                               requests, planarity_calls, milp_calls)):
            raise ValueError('Negatif gözlem')
        # Bound tightening and new verified witnesses have value even without
        # an immediate edge gain. Cap discovery reward to avoid rewarding spam.
        utility = gain + .75*bound_gain + .08*min(5, certificates)
        cost = 1 + elapsed/.05 + requests/100 + planarity_calls/20 + milp_calls/2
        reward = utility/cost
        s = self.stats[name]
        s['calls'] += 1
        for k,v in [('reward',reward),('gain',gain),('bound_gain',bound_gain),
                    ('certificates',certificates),('requests',requests),
                    ('planarity_calls',planarity_calls),('milp_calls',milp_calls),
                    ('seconds',elapsed),('allocated_seconds',allocated)]:
            s[k] += v
        s['overruns'] += int(elapsed > allocated)
        self.total += 1
        self.stagnation = 0 if gain or bound_gain else self.stagnation + 1
        return reward

    def summary(self):
        return {'policy':'cost_aware_ucb', 'selections':self.total,
                'stagnation':self.stagnation,
                'operators':{n:dict(s, mean_reward=s['reward']/max(1,s['calls']))
                             for n,s in self.stats.items()}}
