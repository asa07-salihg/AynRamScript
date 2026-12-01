"""Sensitivity analysis: sample uncertain model constants (Latin hypercube), keep only the
'worlds' that still reproduce what we observed on the Thor (no script -> mostly killed,
v1 script -> survives), and compare v1 vs the real current script in those worlds."""
import json, os, random, sys
from multiprocessing import Pool
import model
from model import Thor, make_workload
from policies import NoScript, ShellV4, v1_policy

DEFAULTS = {k: getattr(Thor, k) for k in ("C0", "C1", "K0", "KS", "CF", "ADJ50_HOLD", "WM_SCALE", "HOT_SET", "LMK_MIN_ADJ")}
RANGES = {"C0": (0.15, 0.6), "C1": (0.5, 1.4), "K0": (200, 520), "KS": (1.0, 3.0), "CF": (0.8, 3.0),
          "ADJ50_HOLD": (5, 60), "WM_SCALE": (0.5, 2.0), "HOT_SET": (50, 400)}
NS = int(os.environ.get("NS", 15))


def lhs(n, seed=11):
    rng = random.Random(seed)
    cols = {}
    for k, (lo, hi) in RANGES.items():
        bins = [(i + rng.random()) / n for i in range(n)]
        rng.shuffle(bins)
        cols[k] = [lo + b * (hi - lo) for b in bins]
    sets = [{k: cols[k][i] for k in RANGES} for i in range(n)]
    for i, s in enumerate(sets):
        s["LMK_MIN_ADJ"] = 0 if i % 2 else 50   # lmkd source: critical (NOT_RESPONDING) kills allow adj 0
    return sets


def job(a):
    wi, params, pol, spike, seed = a
    for k, v in DEFAULTS.items():
        setattr(Thor, k, v)
    for k, v in params.items():
        setattr(Thor, k, v)
    model.SPIKE = spike
    rng = random.Random(seed)
    segs = rng.choice([0, 0, 1, 3]); cache = rng.uniform(3000, 6500)
    sim = Thor(rng, segs_online=segs, init_cache=cache, workload=make_workload(rng, True, 900.0))
    p = {"none": NoScript, "v1": v1_policy, "cur": ShellV4}[pol]()
    r = p.run(sim, 900.0)
    return (wi, pol, spike, r.crashed, len(r.drops))


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    worlds = lhs(n)
    jobs = [(i, w, pol, sp, s) for i, w in enumerate(worlds)
            for (pol, sp) in (("none", 1.0), ("v1", 1.0), ("v1", 1.25), ("cur", 1.0), ("cur", 1.25))
            for s in range(NS)]
    with Pool(os.cpu_count()) as pool:
        res = pool.map(job, jobs, chunksize=4)
    agg = {}
    for wi, pol, sp, cr, nd in res:
        a = agg.setdefault((wi, pol, sp), [0, 0, 0]); a[0] += cr; a[1] += 1; a[2] += nd
    json.dump({"worlds": worlds, "agg": {f"{k[0]}|{k[1]}|{k[2]}": v for k, v in agg.items()}}, open("sens_results.json", "w"))
    plaus = [i for i in range(n) if agg[(i, "none", 1.0)][0] >= NS * 2 // 3 and agg[(i, "v1", 1.0)][0] <= 1]
    print(f"{n} sampled worlds, {len(plaus)} reproduce the observations (no script killed >=2/3, v1 survives)")
    print(f"{'world':>5} {'minadj':>6} {'C1':>5} {'K0':>4} {'CF':>4} {'hold':>4} {'wm':>4} {'hot':>4} | none | v1 x1.0 v1 x1.25 | cur x1.0 cur x1.25 | drops v1/cur")
    tot = {"v1_1": 0, "v1_125": 0, "c_1": 0, "c_125": 0}
    for i in plaus:
        w = worlds[i]
        g = lambda p, s: agg[(i, p, s)][0]
        d = lambda p: agg[(i, p, 1.0)][2] / NS
        tot["v1_1"] += g("v1", 1.0); tot["v1_125"] += g("v1", 1.25); tot["c_1"] += g("cur", 1.0); tot["c_125"] += g("cur", 1.25)
        print(f"{i:5d} {w['LMK_MIN_ADJ']:6d} {w['C1']:5.2f} {w['K0']:4.0f} {w['CF']:4.1f} {w['ADJ50_HOLD']:4.0f} {w['WM_SCALE']:4.1f} {w['HOT_SET']:4.0f} |"
              f" {g('none',1.0):2d}/{NS} | {g('v1',1.0):2d}/{NS}   {g('v1',1.25):2d}/{NS}   | {g('cur',1.0):2d}/{NS}    {g('cur',1.25):2d}/{NS}    | {d('v1'):4.0f}/{d('cur'):3.0f}")
    m = len(plaus) * NS
    print(f"TOTAL over plausible worlds: v1 {tot['v1_1']}/{m} (x1.0) {tot['v1_125']}/{m} (x1.25) | "
          f"current script {tot['c_1']}/{m} (x1.0) {tot['c_125']}/{m} (x1.25)")
    implaus = [i for i in range(n) if i not in plaus]
    print("rejected worlds (none crash, v1 crash @x1.0):", [(i, agg[(i,'none',1.0)][0], agg[(i,'v1',1.0)][0]) for i in implaus])
