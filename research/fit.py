"""Fit the model to the real 07:41 session log (script v1: every 5 s, drop if MemFree < 2 GB).
Targets: no drop before t~152 s, the four MemFree plateaus after drops, the big drops, drop count."""
import itertools, os, random, statistics as st, sys
from model import Thor, make_workload
from policies import v1_policy

HERE = os.path.dirname(os.path.abspath(__file__))

def load():
    rows = []
    for l in open(os.path.join(HERE, "data", "real_v1_0741.txt")):   # found from any folder
        a, b, c = l.split(); h, m, s = map(int, a.split(":"))
        rows.append((h * 3600 + m * 60 + s - (7 * 3600 + 41 * 60 + 3), int(b) / 1024, int(c) / 1024))
    return rows

WIN = ((220, 560), (570, 660), (672, 805), (815, 900))

def feats(drops, frees):
    f = {}
    for (a, b) in WIN:
        v = [x for (t, x) in frees if a < t < b]
        f[(a, b)] = st.median(v) if v else 3000.0
    f["n"] = len(drops); f["first"] = drops[0][0] if drops else 900.0
    f["big"] = sorted(round(t) for (t, g) in drops if g > 200)
    small = [g for (t, g) in drops if t > 230 and g < 100]
    f["gain"] = st.median(small) if small else 0.0
    return f

def score(fr, fs):
    e = sum(((fr[w] - fs[w]) / 100.0) ** 2 for w in WIN)          # plateau error in 100 MB units
    e += ((fr["n"] - fs["n"]) / 20.0) ** 2 + ((fr["first"] - fs["first"]) / 20.0) ** 2
    e += ((fr["gain"] - fs["gain"]) / 5.0) ** 2
    return e

def simulate(segs, cache, boot, extra, stream, seed=0, jitter=False, length=900.0):
    rng = random.Random(seed)
    sim = Thor(rng, segs_online=segs, init_cache=cache,
               workload=make_workload(rng, jitter, length, stream=stream, boot_scale=boot, post_extra=extra))
    frees = []
    orig = sim.drop_caches
    def dc():
        g = orig(); frees.append((sim.t, sim.free_total())); return g
    sim.drop_caches = dc
    r = v1_policy().run(sim, length)
    return r, frees, sim

if __name__ == "__main__":
    real = load()
    fr = feats([(t, c - b) for (t, b, c) in real], [(t, c) for (t, b, c) in real])
    print("real:", {str(k): (round(v) if not isinstance(v, list) else v) for k, v in fr.items()})
    best = []
    grid = itertools.product((0, 1, 2, 3), (300, 1500), (0.5, 0.6, 0.75, 1.0), (0, 400, 800, 1200, 1600, 2000), (1.5,), (70.0, 300.0, 1e9))
    for segs, cache, boot, extra, stream, qpsi in grid:
        Thor.QCOM_PSI = qpsi
        r, frees, sim = simulate(segs, cache, boot, extra, stream)
        if r.crashed:
            continue
        fs = feats(r.drops, frees)
        best.append((score(fr, fs), (segs, cache, boot, extra, stream, qpsi), fs))
    best.sort(key=lambda x: x[0])
    for s, p, fs in best[:5]:
        print(f"score {s:6.2f} segs={p[0]} cache={p[1]} boot_scale={p[2]} post_extra={p[3]} stream={p[4]} qcom_psi={p[5]} ->",
              {str(k): (round(v) if not isinstance(v, list) else v) for k, v in fs.items()})
