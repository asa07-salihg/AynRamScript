"""Plus with the parked RAM in the Movable zone (up to 8.1) or in the Normal zone (8.2), in
the memory model.

    python3 research/plus_zone.py [sessions] [spikes] [start]   default 20, "1.0,1.25,1.5", parked

start = parked: the three 1 GB segments are parked when the game starts (8.2 switches them
on as Normal). start = on: they are already on as Movable, as after a fresh boot (8.2 moves
them to Normal).

The model's GPU allocations can only use the Normal zone, as on the device (see the
ramload measurements in FINDINGS.md, section 8). The model is fitted to one game on a
Thor Max; the numbers show which way things go, not exact rates.
"""
import os
import random
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model
from model import Thor, make_workload
from policies import NoScript, ShellV4

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
SPIKES = [float(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "1.0,1.25,1.5").split(",")]
SEGS_ON = 3 if (sys.argv[3] if len(sys.argv) > 3 else "parked") == "on" else 0
LENGTH = 900.0
POLICIES = {
    "no script": lambda: NoScript(),
    "without plus": lambda: ShellV4(overrides={"PLUS": 0}),
    "plus movable": lambda: ShellV4(overrides={"PLUS": 1, "PLUS_ZONE": "movable"}),
    "plus normal": lambda: ShellV4(overrides={"PLUS": 1, "PLUS_ZONE": "normal"}),
}


def one(job):
    name, seed, spike = job
    model.SPIKE = spike
    rng = random.Random(seed)
    sim = Thor(rng, segs_online=SEGS_ON, init_cache=rng.uniform(3000, 6500), workload=make_workload(rng, True, LENGTH))
    r = POLICIES[name]().run(sim, LENGTH)
    return name, spike, r.crashed, sum(1 for k in r.kills if k[1] != "com.droiddeck.launcher"), len(r.drops), r.max_psi


if __name__ == "__main__":
    jobs = [(p, s, sp) for sp in SPIKES for p in POLICIES for s in range(N)]
    with Pool(os.cpu_count()) as pool:
        rows = pool.map(one, jobs, chunksize=1)
    print(f"{'spikes':>6}  {'':<13} {'game closed':>12} {'other kills':>12} {'drops':>6} {'max PSI ms/s':>13}")
    for sp in SPIKES:
        for p in POLICIES:
            r = [x for x in rows if x[0] == p and x[1] == sp]
            print(f"{sp:>6.2f}  {p:<13} {sum(x[2] for x in r):>6} of {len(r):<3} {sum(x[3] for x in r):>12} "
                  f"{sum(x[4] for x in r):>6} {max(x[5] for x in r):>13.0f}")
