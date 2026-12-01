import random, itertools, sys
import model
from model import Thor, make_workload
from policies import NoScript, v1_policy
def rate(pol_f, n=30):
    c=0; mp=[]
    for s in range(n):
        rng=random.Random(s); segs=rng.choice([0,0,1,3]); cache=rng.uniform(3000,6500)
        sim=Thor(rng,segs,cache,make_workload(rng,True)); r=pol_f().run(sim,900)
        c+=r.crashed; mp.append(sim.max_psi)
    mp.sort(); return c, mp[len(mp)//2], mp[-1]
for SPK,K0,HOLD in itertools.product([1.0,1.25,1.5],[350,200],[10.0,60.0]):
    model.SPIKE=SPK; Thor.K0=K0; Thor.ADJ50_HOLD=HOLD; Thor.C1=0.9; CF=Thor.CF
    a=rate(NoScript); b=rate(v1_policy)
    print(f"SPK={SPK} K0={K0} HOLD={HOLD}: none {a[0]}/30 | v1 {b[0]}/30 medPSI {b[1]:.0f} maxPSI {b[2]:.0f}",flush=True)
