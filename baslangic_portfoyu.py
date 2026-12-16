"""Measured, block-local adaptive portfolio scheduling; no learned test-set weights."""
import math


class PortfolioScheduler:
    def __init__(self,names,edges,total):
        self.names=tuple(names)
        self.total=max(0.,total)
        self.edges=max(1,edges)
        # Reference methods are productive in short-budget diagnostics.
        # A cheap prior, not a fitted model or a guaranteed ordering.
        self.prior={'ldt':1.3,'delta':1.5 if edges>=80 else 1.2,
                    'multistart':.65,'greedy':.4}
        self.stats={n:[] for n in names}
        self.calls=0

    def choose(self,remaining):
        if remaining<.001 or not self.names or self.calls>=2*len(self.names):
            return None
        unseen=[n for n in self.names if not self.stats[n]]
        if unseen:
            name=max(unseen,key=lambda n:self.prior[n])
            # Reserve roughly half the original interval for exploitation.
            weight=sum(self.prior[n] for n in self.names)
            seconds=min(remaining,max(.001,self.total*.55*self.prior[name]/weight))
            return name,seconds,'explore'
        eligible=[n for n in self.names if len(self.stats[n])<2]
        if not eligible: return None
        def score(n):
            records=self.stats[n]
            return sum(x['reward'] for x in records)/len(records)+.05*self.prior[n]+.04*math.sqrt(math.log(self.calls+1)/len(records))
        name=max(eligible,key=score)
        # A second attempt receives a larger continuous slice; no restart
        # beyond the bounded second pass.
        return name,min(remaining,max(.001,remaining*.70 if len(eligible)>1 else remaining)),'exploit'

    def observe(self,name,elapsed,allocated,quality,gain,valid):
        if name not in self.stats or min(elapsed,allocated,quality,gain)<0:
            raise ValueError('Invalid portfolio observation')
        # Candidate quality above the initial incumbent, plus marginal gain.
        # Normalize by block size and elapsed time; no reward for invalid output.
        reward=((quality+gain)/self.edges)/(1+elapsed/.02) if valid else 0.
        self.stats[name].append({'reward':reward,'seconds':elapsed,'allocated_seconds':allocated,
                                 'quality':quality,'gain':gain,'valid':bool(valid)})
        self.calls+=1
        return reward
