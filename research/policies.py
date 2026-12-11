"""Policies: none, v1 (the script that worked: 5 s, 2 GB, sync), v3 (1 GB now / 2 GB every 30 s),
and the REAL v4 shell script co-simulated through test hooks."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))
from harness import SCRIPT, instrument  # the same hooks the behaviour tests use

from model import DT

GB = 1024.0


class Result:
    def __init__(self, sim, policy, length):
        self.crashed = sim.crash_t is not None
        self.crash_t = sim.crash_t
        self.kills = sim.kills
        self.drops = sim.drops
        self.min_free = sim.min_free
        self.max_psi = sim.max_psi
        self.hot_miss = sim.hot_miss
        self.seg_onlined = sim.seg_onlined
        self.length = length
        self.checks = getattr(policy, "checks", 0)
        self.forks = getattr(policy, "forks", 0)
        self.syncs = getattr(policy, "syncs", 0)
        self.reasons = getattr(policy, "reasons", {})
        self.log = getattr(policy, "logtext", "")


def done(sim, length):
    return sim.t >= length - DT / 2 or sim.crash_t is not None


def advance(sim, seconds, length):
    end = min(sim.t + seconds, length)
    n = int(round((end - sim.t) / DT))
    for _ in range(max(0, n)):
        if sim.crash_t is not None:
            break
        sim.step()


class NoScript:
    name = "none"

    def run(self, sim, length):
        advance(sim, length, length)
        return Result(sim, self, length)


class PyPoll:
    """Generic polling policy written in Python (for the old scripts)."""

    def __init__(self, name, poll, decide, fork_loop, fork_drop, sync=False):
        self.name, self.poll, self.decide = name, poll, decide
        self.fork_loop, self.fork_drop, self.sync = fork_loop, fork_drop, sync

    def run(self, sim, length):
        self.checks = self.forks = self.syncs = 0
        self.reasons = {}
        st = {"last": -1e9}
        while not done(sim, length):
            self.checks += 1
            self.forks += self.fork_loop
            free = sim.free_total()
            why = self.decide(free, sim.t, st)
            if why:
                if self.sync:
                    self.syncs += 1
                sim.drop_caches()
                st["last"] = sim.t
                self.forks += self.fork_drop
                self.reasons[why] = self.reasons.get(why, 0) + 1
            advance(sim, self.poll, length)
        return Result(sim, self, length)


def v1_policy():
    # while: free=$(grep|tr|cut) ; if <2GB: sync; echo 1; after=$(grep|tr|cut); echo "$(date)" ; sleep 5
    return PyPoll("v1 (5s, <2GB, sync)", 5.0,
                  lambda f, t, st: "low" if f < 2 * GB else None,
                  fork_loop=5, fork_drop=7, sync=True)


def v3_policy():
    def d(f, t, st):
        if f < 1 * GB:
            return "low"
        if f < 2 * GB and t - st["last"] >= 30:
            return "periodic"
        return None
    # pidof + grep|tr|cut + date + sleep per loop; after-read + date per drop
    return PyPoll("v3 (3s, <1GB now, <2GB/30s)", 3.0, d, fork_loop=7, fork_drop=6)


class ShellV4:
    """Runs the real dropcache_body.sh (mksh) against the simulator."""

    def __init__(self, script=SCRIPT, overrides=None, name=None,
                 app_appear=5.0, shell="mksh"):
        self.script, self.overrides = script, overrides or {}
        self.name = name or "v4 (real script)" + (f" {self.overrides}" if self.overrides else "")
        self.app_appear = app_appear
        self.shell = shell

    def run(self, sim, length):
        wd = tempfile.mkdtemp(prefix="ddsim_")
        try:
            return self._run(sim, length, wd)
        finally:
            shutil.rmtree(wd, ignore_errors=True)

    def _sysfs(self, sim, wd):
        """Fake /sys/devices/system/memory: blocks 352-359 online Movable, 360-383 = three 1 GB
        segments; the last sim.offline segments are offline. Script writes are applied to the sim.
        Files are only rewritten when the segment layout changes."""
        base = os.path.join(wd, "sys")
        normal_segs = self._normal_segs
        if getattr(self, "_sys_layout", None) is not None:
            # 8.2 moves online Movable segments to Normal (offline, then online_kernel)
            for k in range(0, 3 - sim.offline):
                if k in normal_segs:
                    continue
                with open(os.path.join(base, f"memory{360 + 8 * k}", "state")) as f:
                    if f.read(15).startswith("online_kernel") and sim.move_segment_to_normal():
                        normal_segs.add(k)
                        for b in range(360 + 8 * k, 368 + 8 * k):
                            with open(os.path.join(base, f"memory{b}", "valid_zones"), "w") as z:
                                z.write("Normal\n")
            for k in range(3 - sim.offline, 3):
                for b in range(360 + 8 * k, 368 + 8 * k):
                    with open(os.path.join(base, f"memory{b}", "state")) as f:
                        state = f.read(15)
                    if state.startswith(("online_movable", "online_kernel")):
                        self.onlined_by_script += 1
                        sim.online_segment("Normal" if state.startswith("online_kernel") else "Movable")
                        if state.startswith("online_kernel"):
                            normal_segs.add(k)
                        break
                    break  # script writes every block of a segment; checking the first is enough
        if getattr(self, "_sys_layout", None) == sim.offline:
            return
        self._sys_layout = sim.offline
        online_segs = 3 - sim.offline
        for b in range(352, 384):
            d = os.path.join(base, f"memory{b}")
            os.makedirs(d, exist_ok=True)
            off = b >= 360 and (b - 360) // 8 >= online_segs
            with open(os.path.join(d, "state"), "w") as f:
                f.write("offline\n" if off else "online\n")
            seg = (b - 360) // 8 if b >= 360 else None
            with open(os.path.join(d, "valid_zones"), "w") as f:
                f.write("Movable Normal\n" if off else "Normal\n" if seg in normal_segs else "Movable\n")

    def _write_state(self, sim, wd):
        self._sysfs(sim, wd)
        with open(os.path.join(wd, "meminfo.tmp"), "w") as f:
            for k, v in sim.meminfo_kb().items():
                f.write(f"{k + ':':<16}{v:>8} kB\n")
        os.replace(os.path.join(wd, "meminfo.tmp"), os.path.join(wd, "meminfo"))
        with open(os.path.join(wd, "clock"), "w") as f:
            f.write(f"{100000 + int(sim.t)}\n")
        with open(os.path.join(wd, "psi"), "w") as f:
            a10 = sim.psi10_sum / 10000.0 * 100.0
            f.write(f"some avg10={a10:.2f} avg60=0.00 avg300=0.00 total={int(sim.stall_total * 1000)}\n"
                    f"full avg10={a10:.2f} avg60=0.00 avg300=0.00 total={int(sim.stall_total * 1000)}\n")
        alive = sim.dd.alive and sim.t >= self.app_appear
        for d in os.listdir(os.path.join(wd, "proc")):
            if not alive or d != sim.dd_pid:
                os.rmdir(os.path.join(wd, "proc", d))
        piddir = os.path.join(wd, "proc", sim.dd_pid)
        if alive and not os.path.isdir(piddir):
            os.makedirs(piddir)
        return alive

    def _run(self, sim, length, wd):
        self._sys_layout = None
        self._normal_segs = set()         # a policy object may be run for more than one session
        self.onlined_by_script = 0
        os.makedirs(os.path.join(wd, "proc"))
        path = instrument(self.script, wd, self.overrides)
        env = dict(os.environ, SIMDIR=wd, SIMMEM=os.path.join(wd, "meminfo"),
                   SIMPROC=os.path.join(wd, "proc"), SIMCLOCK=os.path.join(wd, "clock"),
                   SIMPSI=os.path.join(wd, "psi"), SIMSYS=os.path.join(wd, "sys"))
        self._write_state(sim, wd)
        p = subprocess.Popen([self.shell, path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, bufsize=1, env=env)
        self.checks = self.forks = self.syncs = 0
        self.reasons = {}
        naps = finds = 0
        stopping = False
        while True:
            line = p.stdout.readline()
            if not line:
                break
            cmd = line.split()
            if cmd[0] == "S":
                naps += 1
                if not stopping:
                    advance(sim, float(cmd[1]), length)
                    if done(sim, length):
                        stopping = True
                        open(os.path.join(wd, "dropcache_stop"), "w").close()
                self._write_state(sim, wd)
                p.stdin.write("ok\n")
            elif cmd[0] == "D":
                sim.drop_caches()
                self._write_state(sim, wd)
                p.stdin.write("ok\n")
            elif cmd[0] == "P":
                finds += 1
                alive = self._write_state(sim, wd)
                p.stdin.write(sim.dd_pid + "\n" if alive else "\n")
            p.stdin.flush()
        p.wait(timeout=10)
        logtext = open(os.path.join(wd, "dropcache_log.txt")).read()
        self.logtext = logtext
        for m in re.finditer(r"drop\((\w+)\)", logtext):
            self.reasons[m.group(1)] = self.reasons.get(m.group(1), 0) + 1
        nlog = logtext.count("\n")
        self.checks = naps
        # sleep per nap, $(pidof) = subshell+pidof, log line = $(stamp)+date, $(wc)+wc, chmod
        self.forks = naps + 2 * finds + 5 * nlog
        self.exit_code = p.returncode
        self.stderr = p.stderr.read()
        self.lock_left = os.path.exists(os.path.join(wd, "dropcache.lock"))
        r = Result(sim, self, length)
        r.exit_code, r.stderr, r.lock_left = p.returncode, self.stderr, self.lock_left
        return r
