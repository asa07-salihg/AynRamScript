"""Hard scenarios: background download, the app restart, sleep mid-game (Qualcomm puts
segments offline again), 3 GB online/offline at start."""
import os, random
from multiprocessing import Pool
import model
from model import Thor, make_workload
from policies import NoScript, ShellV4, v1_policy

N = int(os.environ.get("N", 40))
SCEN = {
    "baseline":            dict(length=900),
    "download 20MB/s":     dict(length=900, download=(150, 900, 20.0)),
    "download 60MB/s":     dict(length=900, download=(150, 900, 60.0)),
    "restart the app":   dict(length=1300, restart=(450, 500)),
    "sleep 10min + reload": dict(length=1500, pause=(400, 1000)),
    "3GB offline at start": dict(length=900, segs=0),
    "3GB online at start":  dict(length=900, segs=3),
    "spike x1.25+download": dict(length=900, download=(150, 900, 20.0), spike=1.25),
}


def job(a):
    sc, pol, seed = a
    cfg = SCEN[sc]
    model.SPIKE = cfg.get("spike", 1.0)
    rng = random.Random(seed)
    segs = rng.choice([0, 0, 1, 3]); cache = rng.uniform(3000, 6500)
    segs = cfg.get("segs", segs)
    L = cfg["length"]
    w = make_workload(rng, True, L,
                      restart_at=cfg["restart"][1] if "restart" in cfg else None,
                      wake_at=cfg["pause"][1] if "pause" in cfg else None)
    sim = Thor(rng, segs_online=segs, init_cache=cache, workload=w)
    sim.download = cfg.get("download"); sim.restart = cfg.get("restart"); sim.pause = cfg.get("pause")
    p = {"none": NoScript, "v1": v1_policy, "cur": ShellV4}[pol]()
    r = p.run(sim, L)
    return (sc, pol, r.crashed, len(r.drops) / (L / 3600), getattr(r, "exit_code", 0), getattr(r, "lock_left", False))


if __name__ == "__main__":
    jobs = [(sc, pol, s) for sc in SCEN for pol in ("none", "v1", "cur") for s in range(N)]
    with Pool(os.cpu_count()) as pool:
        res = pool.map(job, jobs, chunksize=4)
    print(f"{'scenario':22s} {'none':>8s} {'v1':>8s} {'current':>8s}   drops/h v1 / current   script anomalies")
    for sc in SCEN:
        g = lambda p: sum(r[2] for r in res if r[0] == sc and r[1] == p)
        dh = lambda p: sum(r[3] for r in res if r[0] == sc and r[1] == p) / N
        an = sum(1 for r in res if r[0] == sc and r[1] == "cur" and (r[4] not in (0, None) or r[5]))
        print(f"{sc:22s} {g('none'):3d}/{N:<4d} {g('v1'):3d}/{N:<4d} {g('cur'):3d}/{N:<4d}   {dh('v1'):6.0f} / {dh('cur'):<6.0f}        {an}")
