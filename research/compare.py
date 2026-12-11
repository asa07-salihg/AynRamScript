"""Monte Carlo comparison of policies. The v4 rows run the REAL dropcache_body.sh under mksh."""
import json
import os
import random
import statistics as st
import sys
from multiprocessing import Pool

import model
from model import Thor, make_workload
from policies import NoScript, ShellV4, v1_policy, v3_policy

V71 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "dropcache_body_v7.1.sh")

LENGTH = float(os.environ.get("LENGTH", 900))
N = int(os.environ.get("N", 40))

POLICIES = {
    "none": lambda: NoScript(),
    "v1": lambda: v1_policy(),
    "v3": lambda: v3_policy(),
    "v5": lambda: ShellV4(),
    "cur": lambda: ShellV4(),
    "v71": lambda: ShellV4(script=V71),
    "v71+": lambda: ShellV4(script=V71, overrides={"ONLINE_MOVABLE": 1}),
    "cur+": lambda: ShellV4(overrides={"PLUS": 1}),
    "v5_cap256": lambda: ShellV4(overrides={"CAP_KB": 262144}),
    "v5_cap1024": lambda: ShellV4(overrides={"CAP_KB": 1048576}),
}


def one(args):
    pol, seed, spike = args
    model.SPIKE = spike
    rng = random.Random(seed)
    segs = rng.choice([0, 0, 1, 3])
    cache = rng.uniform(3000, 6500)
    sim = Thor(rng, segs_online=segs, init_cache=cache, workload=make_workload(rng, True, LENGTH))
    r = POLICIES[pol]().run(sim, LENGTH)
    hours = (r.crash_t or LENGTH) / 3600.0
    return {
        "pol": pol, "seed": seed, "spike": spike, "crash": r.crashed, "crash_t": r.crash_t,
        "drops": len(r.drops), "big": sum(1 for (_, g) in r.drops if g > 512),
        "drops_h": len(r.drops) / hours, "miss_h": r.hot_miss / hours,
        "checks_h": r.checks / hours, "forks_h": r.forks / hours, "syncs_h": r.syncs / hours,
        "bgkills": sum(1 for k in r.kills if k[1] != "com.droiddeck.launcher"),
        "min_free": r.min_free, "max_psi": r.max_psi, "reasons": r.reasons,
        "exit": getattr(r, "exit_code", None), "lock_left": getattr(r, "lock_left", None),
        "stderr": (getattr(r, "stderr", "") or "")[:200],
    }


if __name__ == "__main__":
    pols = sys.argv[1].split(",") if len(sys.argv) > 1 else list(POLICIES)
    spikes = [float(x) for x in (sys.argv[2].split(",") if len(sys.argv) > 2 else ["1.0"])]
    jobs = [(p, s, sp) for sp in spikes for p in pols for s in range(N)]
    with Pool(os.cpu_count()) as pool:
        rows = pool.map(one, jobs, chunksize=1)
    out = os.environ.get("OUT", "results.jsonl")
    with open(out, "a") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    for sp in spikes:
        print(f"\n=== spike x{sp}  ({N} sessions x {LENGTH:.0f} s each) ===")
        print(f"{'policy':12s} {'crash':>6s} {'drops/h':>8s} {'big':>5s} {'miss MB/h':>9s} {'checks/h':>9s} "
              f"{'forks/h':>8s} {'syncs/h':>8s} {'bgkill':>6s} {'p5 free':>8s} {'p95 PSI':>8s}")
        for p in pols:
            rs = [r for r in rows if r["pol"] == p and r["spike"] == sp]
            q = lambda key: st.mean(r[key] for r in rs)
            mf = sorted(r["min_free"] for r in rs)
            ps = sorted(r["max_psi"] for r in rs)
            print(f"{p:12s} {sum(r['crash'] for r in rs):3d}/{len(rs):<2d} {q('drops_h'):8.0f} {q('big'):5.1f} "
                  f"{q('miss_h'):9.0f} {q('checks_h'):9.0f} {q('forks_h'):8.0f} {q('syncs_h'):8.0f} "
                  f"{q('bgkills'):6.2f} {mf[len(mf)//20]:8.0f} {ps[len(ps)*19//20]:8.0f}")
        # every row that ran a real script (the Python policies have no exit code, lock or stderr)
        bad = [r for r in rows if r["spike"] == sp and (r["exit"] not in (0, None) or r["lock_left"] or r["stderr"])]
        print("real-script anomalies (exit!=0 / lock left / stderr):", len(bad), bad[:2])
