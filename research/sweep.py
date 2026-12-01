"""Parameter sweep of the real script (overrides only change the parameter lines)."""
import itertools, json, math, os, random, sys
from multiprocessing import Pool
import model
from model import Thor, make_workload
from policies import ShellV4, v1_policy

N = int(os.environ.get("N", 60))


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h) * 100, min(1.0, c + h) * 100)


def job(a):
    name, ov, spike, seed = a
    model.SPIKE = spike
    rng = random.Random(seed)
    segs = rng.choice([0, 0, 1, 3]); cache = rng.uniform(3000, 6500)
    sim = Thor(rng, segs_online=segs, init_cache=cache, workload=make_workload(rng, True, 900.0))
    p = v1_policy() if name == "v1" else ShellV4(overrides=ov)
    r = p.run(sim, 900.0)
    h = (r.crash_t or 900.0) / 3600
    return (name, spike, r.crashed, len(r.drops) / h, r.forks / h, r.hot_miss / h)


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "1":
        confs = [("v1", {})] + [(f"cap{c}_high{h}", {"CAP_KB": c * 1024, "HIGH_KB": int(h * 1048576)})
                                for c, h in itertools.product((256, 384, 512, 768), (1.5, 2.0, 2.5))]
        spikes = (1.25, 1.5)
    else:
        c, h = int(sys.argv[2]), float(sys.argv[3])
        confs = [("v1", {})] + [(f"cap{c}_high{h}_poll{p}", {"CAP_KB": c * 1024, "HIGH_KB": int(h * 1048576), "POLL": p}) for p in (2, 3, 5)]
        spikes = (1.25, 1.5)
    jobs = [(n, ov, sp, s) for (n, ov) in confs for sp in spikes for s in range(N)]
    with Pool(os.cpu_count()) as pool:
        res = pool.map(job, jobs, chunksize=4)
    print(f"{'config':26s} " + " ".join(f"{'crash x'+str(sp):>22s}" for sp in spikes) + f" {'drops/h':>8s} {'forks/h':>8s} {'reread MB/h':>11s}")
    for n, _ in confs:
        row = f"{n:26s} "
        for sp in spikes:
            rs = [r for r in res if r[0] == n and r[1] == sp]
            k = sum(r[2] for r in rs); lo, hi = wilson(k, len(rs))
            row += f"{k:3d}/{len(rs)} ({lo:4.1f}-{hi:4.1f}%)    "
        rs = [r for r in res if r[0] == n and r[1] == spikes[0]]
        row += f"{sum(r[3] for r in rs)/len(rs):8.0f} {sum(r[4] for r in rs)/len(rs):8.0f} {sum(r[5] for r in rs)/len(rs):11.0f}"
        print(row)
