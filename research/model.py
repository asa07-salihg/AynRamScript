"""
Phenomenological memory model of the AYN Thor Max (16 GB, QCS8550, Android 13) running
UNBEATABLE through the app, built from the measurements collected in this investigation.

Everything is in MB and seconds. dt = 0.05 s.

What is modelled (and where the numbers come from):
  * Zones: Normal 10.9 GB managed (2,856,721 pages), Movable 1 GB always online
    (blocks 352-359) + 3 x 1 GB segments that Qualcomm's mem-offline driver may keep offline
    and onlines one at a time on PSI pressure (blocks 360-383).
  * Movable-capable allocations (anon, page cache) go Movable-first, GPU/KGSL + kernel
    allocations can only use Normal.
  * kswapd reclaims clean, unmapped page cache when a zone drops below its low watermark.
    Reclaim gets slower the more cache (incl. mapped file pages) a zone holds (LRU scanning,
    deactivation, rmap walks). When demand outruns kswapd, the allocating task does direct
    reclaim and stalls; that stall time feeds PSI "full".
  * lmkd: PSI full >= 700 ms in a 1 s window + low free memory -> kill the highest
    oom_score_adj >= 50 (kill_heaviest_task), at most every 100 ms (kill_timeout_ms=100).
  * Second-screen handoff: killing the bottom-screen launcher (adj 100) restarts it as
    SECONDARY_HOME and drops the app from adj 0 to 50 for ~2 s ("fg +50 TOP").
    Killing the app = the crash we saw.
  * Workload timeline from the 07:41 session log (first spike 07:43:35 = t~150 s, story mode
    t~210 s, later spikes t~565/612/671/809 s), sizes from dumpsys (Used RAM ~10 GB at
    Press F, UNBEATABLE GL ~2.44 GB, app/Steam/Wine ~2.4 GB, KGSL +750 MB in 3 s).
  * Steady file streaming during gameplay (~3 MB/s new data -> the 10-20 MB that every 5 s
    drop recovered in the real log) plus a small "hot" set of files re-read in a loop
    (audio/streaming): dropping it forces disk re-reads = stutter proxy.

This is NOT a cycle-accurate kernel. Constants for reclaim cost were tuned so that the model
reproduces what we observed: no script -> lmkd kill at loading spikes; the first 5 s/2 GB
script -> survives with ~137 drops in 15 min, a ~2.9 GB first drop and 10-20 MB steady drops.
"""
import random
from collections import deque

DT = 0.05


class Zone:
    def __init__(self, name, cap, wmin, wlow, whigh):
        self.name = name
        self.cap = cap
        self.wmin, self.wlow, self.whigh = wmin, wlow, whigh
        self.free = cap
        self.anon = 0.0
        self.kern = 0.0   # GPU/KGSL + kernel (Normal only)
        self.drop = 0.0   # clean, unmapped page cache (what drop_caches frees)
        self.mapped = 0.0  # mapped file pages (code of Wine/FEX/game, not droppable)

    def cache(self):
        return self.drop + self.mapped


class Proc:
    def __init__(self, name, adj, mb):
        self.name, self.adj, self.mb, self.alive = name, adj, mb, True


class Thor:
    # reclaim/stall constants (calibrated, see calibrate.py)
    C0 = 0.30      # ms of stall per MB of direct reclaim with an empty LRU
    C1 = 0.90      # extra ms/MB per GB of file cache in the zone
    K0 = 350.0     # kswapd MB/s with an empty LRU
    KS = 2.0       # kswapd slows down as 1/(1 + cacheGB/KS)
    CF = 1.5       # ms/MB compaction stall for GPU (high-order KGSL) allocations when free is low
    PSI_CRIT = 700.0
    QCOM_PSI = 70.0    # PSI (ms/s) that makes mem-offline bring a segment online (inf = never)
    WM_SCALE = 1.0     # watermark scale (unknown on the device)
    HOT_SET = 150.0    # MB of files the game keeps re-reading
    ADJ50_HOLD = 30.0  # s the app stays at adj 50 after the bottom launcher restarts
    LMK_MIN_ADJ = 50

    def __init__(self, rng, segs_online=0, init_cache=5000.0, workload=None, hot_set=None):
        self.rng = rng
        self.t = 0.0
        w = self.WM_SCALE
        self.N = Zone("Normal", 11162.0, 64 * w, 256 * w, 448 * w)
        self.M = Zone("Movable", 1024.0, 16 * w, 64 * w, 128 * w)
        self.offline = 3 - segs_online
        self.M.cap += 1024.0 * segs_online
        self.M.free = self.M.cap
        self.seg_pending = []  # times at which a segment comes online
        self.last_seg_trigger = -10.0
        # idle system: kernel 800 (Normal), system anon 1300, mapped code 500
        self._place_fixed(self.N, kern=800.0, anon=900.0, mapped=500.0)
        self._place_fixed(self.M, anon=400.0)
        bg = [Proc("bg_app_1", 950, 260), Proc("bg_app_2", 925, 200),
              Proc("bg_app_3", 905, 160), Proc("svc", 800, 100)]
        self.procs = bg[:rng.randint(0, 4)] + [Proc("android.ext.services", 100, 60),
                                               Proc("launcher3_secondary", 100, 150)]
        for p in self.procs:
            self.N.free -= p.mb
            self.N.anon += p.mb
        self.dd = Proc("com.droiddeck.launcher", 0, 0)
        self.dd_adj_restore = None
        # idle page cache: Movable first, then Normal
        self._fill_cache(init_cache)
        self.hot_set = hot_set if hot_set is not None else self.HOT_SET
        self.hot_cached = 0.0
        self.pending = 0.0  # demand that could not be satisfied yet (blocked allocations)
        self.psi = deque()  # (t, stall_ms)
        self.psi_sum = 0.0
        self.psi10 = deque()
        self.psi10_sum = 0.0
        self.stall_total = 0.0  # ms, like /proc/pressure/memory full total (in ms)
        self.last_kill = -10.0
        self.workload = workload or []
        # metrics
        self.crash_t = None
        self.crash_state = None   # what memory looked like when lmkd closed the app
        self.kills = []
        self.min_free = 1e9
        self.max_psi = 0.0
        self.hot_miss = 0.0
        self.drops = []
        self.seg_onlined = 0
        self.freeing = []
        # scenarios
        self.pause = None        # (t0, t1): device asleep mid-game; Qualcomm may offline segments
        self.download = None     # (t0, t1, MB/s): background download writing files
        self.restart = None      # (t_close, t_open): The app closed and opened again
        self.dd_pid = "4242"
        self._paused_done = False
        self._closed = False
        self._base_anon = None

    # ---------- setup helpers ----------
    def _place_fixed(self, z, kern=0.0, anon=0.0, mapped=0.0):
        z.kern += kern; z.anon += anon; z.mapped += mapped
        z.free -= kern + anon + mapped

    def _fill_cache(self, mb):
        for z in (self.M, self.N):
            take = min(mb, max(0.0, z.free - z.whigh * 2))
            z.free -= take; z.drop += take; mb -= take

    # ---------- reporting ----------
    def free_total(self):
        return self.N.free + self.M.free

    def meminfo_kb(self):
        drop = self.N.drop + self.M.drop
        mapped = self.N.mapped + self.M.mapped
        f = self.free_total()
        kb = lambda x: int(max(0.0, x) * 1024)
        return {
            "MemTotal": 15621188,
            "MemFree": kb(f),
            "MemAvailable": kb(f + drop + 0.5 * mapped),
            "Cached": kb(drop + mapped),
            "Active(file)": kb(0.5 * (drop + mapped)),
            "Inactive(file)": kb(0.5 * (drop + mapped)),
            "Mapped": kb(mapped),
            "AnonPages": kb(self.N.anon + self.M.anon),
        }

    # ---------- memory operations ----------
    def _cost(self, z):
        return self.C0 + self.C1 * (z.cache() / 1024.0)

    def _alloc(self, kind, mb):
        """Allocate mb; returns stall ms. Unsatisfiable rest goes to self.pending."""
        if mb <= 0:
            return 0.0
        zones = [self.M, self.N] if kind in ("anon", "file") else [self.N]
        stall = 0.0
        if kind == "kern":
            # KGSL wants higher-order pages: with little free memory the kernel has to compact,
            # and compaction is slower the more (mapped) file cache it has to move or reclaim.
            z = self.N
            stall += mb * self.CF * max(0.0, 1.0 - z.free / 1024.0) * (1.0 + z.cache() / 1024.0 / 2.0)
        # fast path above the low watermark (zone fallback), then the slow path down to min
        for mark in ("wlow", "wmin"):
            for z in zones:
                take = min(mb, max(0.0, z.free - getattr(z, mark)))
                if take > 0:
                    z.free -= take; self._account(z, kind, take); mb -= take
                if mb <= 0:
                    return stall
        for z in zones:  # direct reclaim from clean cache
            avail = z.drop - (self.hot_cached if z is self.N else 0.0) * 0.5
            r = min(mb, max(0.0, avail))
            if r > 0:
                stall += r * self._cost(z)
                z.drop -= r; self._account(z, kind, r); mb -= r
            if mb <= 0:
                return stall
        self.pending += mb  # nothing left to reclaim: blocked until lmkd frees memory
        return stall

    def _account(self, z, kind, mb):
        if kind == "anon":
            z.anon += mb
        elif kind == "file":
            z.drop += mb
        else:
            z.kern += mb

    def _release(self, mb):
        # game frees memory: half anon (Movable first), half GPU (Normal)
        a = mb * 0.5
        for z in (self.M, self.N):
            r = min(a, max(0.0, z.anon - 1300.0 * (z is self.N)))
            z.anon -= r; z.free += r; a -= r
        g = min(mb * 0.5, max(0.0, self.N.kern - 800.0))
        self.N.kern -= g; self.N.free += g

    def drop_caches(self):
        freed = 0.0
        for z in (self.N, self.M):
            freed += z.drop
            z.free += z.drop
            z.drop = 0.0
        self.hot_cached = 0.0
        self.drops.append((self.t, freed))
        return freed

    def _kswapd(self, dt):
        for z in (self.M, self.N):
            if z.free < z.wlow or (getattr(z, "_ks", False) and z.free < z.whigh):
                z._ks = True
                rate = self.K0 / (1.0 + z.cache() / 1024.0 / self.KS)
                avail = z.drop - (self.hot_cached if z is self.N else 0.0)
                r = min(rate * dt, max(0.0, avail), z.whigh - z.free)
                if r > 0:
                    z.drop -= r; z.free += r
            else:
                z._ks = False

    def _psi_add(self, stall_ms):
        self.psi.append((self.t, stall_ms))
        self.psi_sum += stall_ms
        while self.psi and self.psi[0][0] <= self.t - 1.0:
            self.psi_sum -= self.psi.popleft()[1]
        self.max_psi = max(self.max_psi, self.psi_sum)
        self.stall_total += stall_ms
        self.psi10.append((self.t, stall_ms))
        self.psi10_sum += stall_ms
        while self.psi10 and self.psi10[0][0] <= self.t - 10.0:
            self.psi10_sum -= self.psi10.popleft()[1]

    def _lmkd(self):
        if self.psi_sum < self.PSI_CRIT or self.t - self.last_kill < 0.1:
            return
        recent = sum(ms for (ts, ms) in self.psi if ts > self.t - 0.1)
        if recent < 50.0:   # only while tasks are still stalling right now
            return
        cands = [p for p in self.procs if p.alive and p.adj >= self.LMK_MIN_ADJ]
        if self.dd.alive and self.dd.adj >= self.LMK_MIN_ADJ:
            cands.append(self.dd)
        if not cands:
            return
        top = max(p.adj for p in cands)
        victim = max((p for p in cands if p.adj == top), key=lambda p: p.mb)
        self.last_kill = self.t
        victim.alive = False
        self.kills.append((round(self.t, 2), victim.name, victim.adj))
        if victim is self.dd:
            self.crash_t = self.t
            self.crash_state = {"t": round(self.t, 1), "drop": round(self.N.drop + self.M.drop),
                                "dropN": round(self.N.drop), "free": round(self.free_total()),
                                "freeN": round(self.N.free), "pending": round(self.pending),
                                "mapped": round(self.N.mapped + self.M.mapped), "psi": round(self.psi_sum),
                                "segs_off": self.offline}
            return
        self.freeing.append((self.t + 0.1, victim.mb))  # process teardown takes ~100 ms
        if victim.name == "launcher3_secondary":
            # SECONDARY_HOME restarts and takes top-resumed -> the app adj 0 -> 50
            self.dd.adj = 50
            self.dd_adj_restore = self.t + self.ADJ50_HOLD
            p = Proc("launcher3_secondary", 0, 150)  # restarted, now top on its display
            self.procs.append(p)
            self.pending += 150.0

    def online_segment(self, zone="Movable"):
        """An offline 1 GB segment is brought online: as Movable by the driver or by the script
        up to 8.1, as Normal by the script from 8.2 on (then GPU allocations can use it too)."""
        if self.offline > 0:
            self.offline -= 1
            z = self.N if zone == "Normal" else self.M
            z.cap += 1024.0; z.free += 1024.0
            self.seg_onlined += 1

    def move_segment_to_normal(self):
        """The script (8.2) moves an online Movable segment to Normal: its free part becomes
        free Normal memory, whatever was in it is migrated along with it."""
        if self.M.cap - 1024.0 < 1024.0:      # the lowest 1 GB of Movable is left alone
            return False
        self.M.cap -= 1024.0; self.N.cap += 1024.0
        take = min(self.M.free, 1024.0)
        self.M.free -= take; self.N.free += take
        rest = 1024.0 - take
        for attr in ("anon", "drop", "mapped"):
            mv = min(getattr(self.M, attr), rest)
            setattr(self.M, attr, getattr(self.M, attr) - mv)
            setattr(self.N, attr, getattr(self.N, attr) + mv)
            rest -= mv
        return True

    def _teardown(self):
        for item in list(self.freeing):
            if self.t >= item[0]:
                self.freeing.remove(item)
                self.N.anon -= item[1]
                self.N.free += item[1]

    def _qcom_online(self):
        if self.offline > 0 and self.psi_sum >= self.QCOM_PSI and self.t - self.last_seg_trigger >= 1.0:
            self.last_seg_trigger = self.t
            self.seg_pending.append(self.t + 0.3)
            self.offline -= 1
        for ts in list(self.seg_pending):
            if self.t >= ts:
                self.seg_pending.remove(ts)
                self.M.cap += 1024.0; self.M.free += 1024.0
                self.seg_onlined += 1

    # ---------- main step ----------
    def _scenario(self):
        """Returns True if this step is spent asleep."""
        if self._base_anon is None:
            self._base_anon = (self.N.anon, self.M.anon, self.N.kern)
        if self.pause and self.pause[0] <= self.t < self.pause[1]:
            if not self._paused_done:
                self._paused_done = True
                # mem-offline puts whole 1 GB segments back offline if they are free enough
                # (free pages first, then drop clean cache, then migrate anon into Normal)
                while self.M.cap > 1024.0:
                    need = 1024.0 + self.M.whigh - self.M.free
                    r = min(max(0.0, need), self.M.drop)
                    self.M.drop -= r; self.M.free += r; need -= r
                    mig = min(max(0.0, need), self.M.anon, max(0.0, self.N.free - 2 * self.N.whigh))
                    self.M.anon -= mig; self.M.free += mig; self.N.anon += mig; self.N.free -= mig; need -= mig
                    if need > 0:
                        break
                    self.M.cap -= 1024.0; self.M.free -= 1024.0; self.offline += 1
            self.t += DT
            return True
        if self.restart:
            tc, to = self.restart
            if tc <= self.t < to and not self._closed:
                self._closed = True
                self.dd.alive = False
                # app + game memory is released
                bN, bM, bK = self._base_anon
                self.N.free += max(0.0, self.N.anon - bN) + max(0.0, self.N.kern - bK)
                self.M.free += max(0.0, self.M.anon - bM)
                self.N.anon, self.M.anon, self.N.kern = min(self.N.anon, bN), min(self.M.anon, bM), min(self.N.kern, bK)
                self.pending = 0.0
            if self.t >= to and self._closed and not self.dd.alive and self.crash_t is None:
                self.dd = Proc("com.droiddeck.launcher", 0, 0)
                self.dd_pid = "5151"
        return False

    def step(self):
        dt = DT
        if self._scenario():
            return
        if self.dd_adj_restore is not None and self.t >= self.dd_adj_restore:
            self.dd.adj = 0; self.dd_adj_restore = None
        stall = 0.0
        # retry blocked allocations first
        if self.pending > 0:
            p, self.pending = self.pending, 0.0
            stall += self._alloc("anon", p)
        anon = gpu = filemb = rel = 0.0
        for (t0, dur, a, g, f, r) in self.workload:
            if t0 <= self.t < t0 + dur:
                k = dt / dur
                anon += a * k; gpu += g * k; filemb += f * k; rel += r * k
        # hot set re-reads during gameplay (after story mode starts)
        if self.t >= 215 and self.hot_set > 0:
            touch = 1.0 * dt
            miss = touch * (1.0 - self.hot_cached / self.hot_set)
            if miss > 0:
                self.hot_miss += miss
                self.hot_cached = min(self.hot_set, self.hot_cached + miss)
                filemb += miss
        if self.download and self.download[0] <= self.t < self.download[1]:
            filemb += self.download[2] * dt
        if self._closed and not self.dd.alive:
            anon = gpu = rel = 0.0  # nothing of the game runs while it is closed
        if rel > 0:
            self._release(rel)
        stall += self._alloc("kern", gpu)
        stall += self._alloc("anon", anon)
        stall += self._alloc("file", filemb)
        if self.pending > 0:
            stall += dt * 1000.0  # tasks blocked on memory for the whole step
        self._psi_add(min(stall, dt * 1000.0))
        self._kswapd(dt)
        self._qcom_online()
        self._teardown()
        self._lmkd()
        self.min_free = min(self.min_free, self.free_total())
        self.t += dt


SPIKE = 1.0  # calibration multiplier for loading spikes


def make_workload(rng, jitter=True, length=900.0, restart_at=None, wake_at=None, offset=0.0, anon_scale=1.0, stream=2.0,
                  boot_scale=1.0, post_extra=0.0):
    """(t0, dur, anon, gpu, file, release) segments, from the 07:41 session timeline."""
    J = (lambda x, s=0.25: x * rng.uniform(1 - s, 1 + s)) if jitter else (lambda x, s=0: x)
    T = (lambda x, s=8.0: x + rng.uniform(-s, s)) if jitter else (lambda x, s=0: x)
    w = []
    # the app + Steam client + Proton/rootfs start (app/Steam/Wine stack ~2.4 GB)
    w.append((0.0, 60.0, J(2400), J(150), J(1800), 0))
    # game boot towards the title screen (two KGSL bursts)
    w.append((60.0, 85.0, J(1500), 0, J(2400), 0))
    tb = T(95.0)
    w.append((tb, J(2.5, .2), 0, J(600), J(150), 0))
    w.append((tb + T(25.0, 5), J(2.5, .2), 0, J(500), J(150), 0))
    # Press F / title load spike (first real-log drop at t~152)
    t1 = T(148.0)
    S = SPIKE
    w.append((t1, J(3.0, .2), J(300), S * J(650), S * J(600), 0))
    # story mode load (real-log spike t~210)
    t2 = T(208.0)
    w.append((t2, J(3.0, .2), J(500), S * J(750), S * J(900), 0))
    # gameplay: steady streaming of new data + slow anon growth
    w.append((215.0, length - 215.0, J(0.2) * min(length - 215.0, 685.0), 0, J(stream) * (length - 215.0), 0))
    # later scene loads (real-log spikes ~565, 612, 671, 809). Each allocates during the load and
    # gives most of it back afterwards; the part kept matches the real MemFree plateau steps
    # (1.2 GB -> 1.0 -> 0.97 -> 0.71 GB, then +0.64 GB after 809).
    for tc, g, a, f, keep in ((565, 300, 250, 500, 200), (612, 250, 150, 400, 30),
                              (671, 150, 250, 300, 260), (809, 500, 300, 800, -640)):
        tt = T(float(tc))
        if tt < length:
            w.append((tt, J(3.0, .2), J(a), S * J(g), S * J(f), 0))
            w.append((tt + 6.0, 4.0, 0, 0, 0, max(0.0, J(a) + S * J(g) - keep)))
    if restart_at is not None:  # The app opened again: boot + title + story load again
        for seg in list(w[:6]):
            w.append((seg[0] + restart_at,) + tuple(seg[1:]))
    if wake_at is not None:     # after waking up the game reloads the scene
        w.append((wake_at + 5.0, 3.0, J(300), S * J(600), S * J(700), 0))
    # long sessions: keep adding scene loads every 3-8 min
    t = 900.0
    while t < length:
        t += rng.uniform(180, 480)
        if t < length:
            w.append((t, J(3.0, .2), J(250), S * J(400), S * J(600), 0))
            w.append((t + 6.0, 4.0, 0, 0, 0, J(250) + S * J(400)))
    if boot_scale != 1.0:   # memory taken while the app/Steam/the game boot (before the title screen)
        w = [(t0, d, a * boot_scale, g * boot_scale, f, r) if t0 < 140 else (t0, d, a, g, f, r) for (t0, d, a, g, f, r) in w]
    if post_extra:           # extra memory the game keeps after the story-mode load
        w.append((t2 + 4.0, 3.0, post_extra, 0, 0, 0))
    if offset or anon_scale != 1.0:
        w = [(t0 + offset, d, a * anon_scale, g, f, r) for (t0, d, a, g, f, r) in w]
    return w
