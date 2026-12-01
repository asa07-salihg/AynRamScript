import random
import statistics as st
import sys

from model import Thor, make_workload
from policies import NoScript, v1_policy, v3_policy

N = int(sys.argv[1]) if len(sys.argv) > 1 else 60


def session(policy, seed, jitter=True, length=900.0):
    rng = random.Random(seed)
    segs = rng.choice([0, 0, 1, 3])          # often offline after idle, sometimes online
    cache = rng.uniform(3000, 6500)
    sim = Thor(rng, segs_online=segs, init_cache=cache, workload=make_workload(rng, jitter, length))
    return policy.run(sim, length), sim


def summary(name, results):
    crashes = [r for r in results if r.crashed]
    ct = sorted(round(r.crash_t) for r in crashes)
    print(f"{name:32s} crash {len(crashes):3d}/{len(results)}  crash times {ct[:12]}")


# 1) No script: where does it die, and what does memory look like at Press F (t~145)?
rng = random.Random(1)
sim = Thor(rng, segs_online=0, init_cache=5000, workload=make_workload(rng, False))
while sim.t < 146:
    sim.step()
mi = sim.meminfo_kb()
print(f"no-script @Press F: MemFree {mi['MemFree']/1048576:.2f} GB, MemAvailable "
      f"{mi['MemAvailable']/1048576:.2f} GB, Cached {mi['Cached']/1048576:.2f} GB, "
      f"segments onlined {sim.seg_onlined}")
summary("none", [session(NoScript(), s)[0] for s in range(N)])

# 2) v1 (the script from the real successful run) vs the real log
res = [session(v1_policy(), s)[0] for s in range(N)]
summary("v1", res)
r0, s0 = session(v1_policy(), 7, jitter=False)
gains = [g for (t, g) in r0.drops]
steady = [g for (t, g) in r0.drops if t > 300 and g < 100]
print(f"v1 deterministic: drops {len(r0.drops)} (real log: 137); first drop at t={r0.drops[0][0]:.0f}s "
      f"freed {gains[0]/1024:.2f} GB (real: t~152 s, ~2.9 GB); steady gain median "
      f"{st.median(steady):.0f} MB (real: 10-20 MB); min free {r0.min_free/1024:.2f} GB (real: 0.245)")
summary("v3", [session(v3_policy(), s)[0] for s in range(N)])
