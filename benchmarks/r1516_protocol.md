# R15.16 frozen comparison

The 54 prior graphs are training/development data, including former test inputs. Train on historical R15.15 Linux and Windows branch logs. Use only the 16 new external topologies to evaluate generalization. Lock both hashes in r1516.py. Seeds 0,1,2, shuffled paired trials per operating system. No re-tuning on this cohort.

Primary quality is the R15.16 observer score at 250 ms versus completed R15.15. Report per-pair and graph-average losses, with no tolerance for a full retention claim. A late return (>=250 ms) separately fails the deadline objective. Primary cost is median external wall time relative to R15.14 and R15.15. Also report P95, P99, counts of additional searches, matched Delta score at min(Delta completion, 250 ms), and exact two-sided sign test excluding ties plus descriptive 95% graph bootstrap intervals. No pooling across OS. No release.
