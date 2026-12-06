"""Same seeds, same simulated sessions: the 7.2 script (data/dropcache_body_v7.2.sh) against the current
16gb package. As shipped (the two optional refinements off) the drops must match one for one.

    python3 research/compare_72.py [sessions]        default 8, each run with and without plus
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model
from model import Thor, make_workload
from policies import ShellV4

N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
OLD = os.path.join(HERE, "data", "dropcache_body_v7.2.sh")      # 7.2 as it was released


def session(seed, make):
    model.SPIKE = 1.25
    rng = random.Random(seed)
    segs = rng.choice([0, 0, 1, 3])
    cache = rng.uniform(3000, 6500)
    sim = Thor(rng, segs_online=segs, init_cache=cache, workload=make_workload(rng, True, 900.0))
    p = make()
    r = p.run(sim, 900.0)
    # the decision is the part both versions log; 8.0 adds a measurement behind it
    drops = [l.split(" ", 1)[1].split(" normal_free")[0] for l in p.logtext.splitlines() if "drop(" in l]
    return r.crashed, r.crash_t, drops


same = total = 0
new_drops = old_drops = new_crash = old_crash = 0
for seed in range(N):
    for plus in (0, 1):
        old = session(seed, lambda: ShellV4(script=OLD, overrides={"ONLINE_MOVABLE": plus}))
        off = session(seed, lambda: ShellV4(overrides={"PLUS": plus, "PLUS_ZONE": "movable"}))
        new = session(seed, lambda: ShellV4(overrides={"PLUS": plus, "PLUS_ZONE": "movable", "FAST_POLL": 1, "REREAD_KB": 131072}))
        total += 1
        same += old == off
        old_drops += len(old[2]); new_drops += len(new[2])
        old_crash += old[0]; new_crash += new[0]
print(f"current package (plus in the Movable zone, as 7.2 did) against 7.2: {same} of {total} sessions identical")
print(f"current package with both refinements on against 7.2 in the model: drops {new_drops} vs {old_drops}, sessions killed {new_crash} vs {old_crash}")
