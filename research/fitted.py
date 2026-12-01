"""Policy comparison in the world fitted to the real 07:41 log, plus crash forensics."""
import os, random, statistics as st, sys
from multiprocessing import Pool
import model
from model import Thor, make_workload
from policies import NoScript, ShellV4, v1_policy

V71 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "dropcache_body_v7.1.sh")
from sweep import wilson

N = int(os.environ.get("N", 60))
POLS = os.environ.get("POLS", "none,v1,cur,cur+").split(",")

def job(a):
    pol, spike, qpsi, seed = a
    Thor.QCOM_PSI = qpsi
    model.SPIKE = spike
    rng = random.Random(seed)
    cache = rng.uniform(300, 1500)
    sim = Thor(rng, segs_online=1, init_cache=cache,
               workload=make_workload(rng, True, 900.0, stream=1.5, boot_scale=1.0, post_extra=1200))
    p = {"none": NoScript, "v1": v1_policy, "cur": ShellV4,
         "cur+": lambda: ShellV4(overrides={"PLUS": 1}),
         "v71+": lambda: ShellV4(script=V71, overrides={"ONLINE_MOVABLE": 1})}[pol]()
    r = p.run(sim, 900.0)
    return (pol, spike, qpsi, r.crashed, len(r.drops) / ((r.crash_t or 900) / 3600), getattr(sim, "crash_state", None))

if __name__ == "__main__":
    jobs = [(p, sp, q, s) for q in (300.0, 1e9) for sp in (1.0, 1.25, 1.5) for p in POLS for s in range(N)]
    with Pool(os.cpu_count()) as pool:
        res = pool.map(job, jobs, chunksize=4)
    for q in (300.0, 1e9):
        print(f"\n--- fitted world, Qualcomm onlining {'on PSI>=300ms/s' if q < 1e8 else 'off'} ---")
        for sp in (1.0, 1.25, 1.5):
            row = f"spike x{sp:<5}"
            for p in POLS:
                rs = [r for r in res if r[0] == p and r[1] == sp and r[2] == q]
                k = sum(r[3] for r in rs); lo, hi = wilson(k, len(rs))
                row += f" | {p:4s} {k:2d}/{len(rs)} ({lo:4.1f}-{hi:4.1f}%) {st.mean(r[4] for r in rs):4.0f}/h"
            print(row)
    print("\n--- crash forensics for the scripts (what was left to drop when lmkd killed the app) ---")
    for r in res:
        if r[0] in ("v1", "cur", "cur+") and r[3] and os.environ.get("FORENSICS"):
            print(r[0], "spike", r[1], "qcom", "on" if r[2] < 1e8 else "off", r[5])
