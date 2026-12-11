"""Reads real dropcache logs and prints what each drop did.

    python3 research/analyze_logs.py research/data/real_v7plus_1107.txt research/data/real_v72_1201.txt

For every drop it works out
  freed   how much file cache the drop removed (cache before - cache after)
  new     how much cache had built up since the previous drop (the script's own estimate)
  again   the drop came back to almost the same cache level as the previous one and freed
          little: the same files were read back in and dropped a second time
Nothing here is simulated; it only counts what the device logged."""
import re
import statistics as st
import sys

DROP = re.compile(r"(\d\d-\d\d) (\d\d):(\d\d):(\d\d) drop\((\w+)\): free (\d+)kB -> (\d+)kB\s+filecache (\d+)kB -> (\d+)kB\s+psi_full10 ([\d.\-]+)")
HB = re.compile(r"(\d\d-\d\d) (\d\d):(\d\d):(\d\d) hb free (\d+)kB filecache (\d+)kB psi_full10 ([\d.\-]+) stall (\d+)ms drops (\d+)")
START = re.compile(r"(\d\d-\d\d) (\d\d):(\d\d):(\d\d) (start v|\S+ started \(pid|DroidDeck started)")
MB = 1024


def secs(m):
    """Seconds, with the day in them so that a log that runs past midnight keeps its order
    (a month is counted as 31 days: only differences within a session are used)."""
    month, day = m.group(1).split("-")
    return ((int(month) * 31 + int(day)) * 24 + int(m.group(2))) * 3600 + int(m.group(3)) * 60 + int(m.group(4))


def load(path):
    """-> list of sessions; a session is the stretch between two app starts."""
    sessions, cur = [], None
    for line in open(path):
        if START.match(line):
            if "started" in line or cur is None:
                cur = {"drops": [], "hb": [], "t0": secs(START.match(line))}
                sessions.append(cur)
            continue
        if cur is None:
            cur = {"drops": [], "hb": [], "t0": None}
            sessions.append(cur)
        m = DROP.match(line)
        if m:
            cur["drops"].append(dict(t=secs(m), rule=m.group(5), free0=int(m.group(6)), free1=int(m.group(7)),
                                     c0=int(m.group(8)), c1=int(m.group(9)), psi=float(m.group(10).replace("-", "0") or 0)))
            continue
        m = HB.match(line)
        if m:
            cur["hb"].append(dict(t=secs(m), free=int(m.group(5)), cache=int(m.group(6)), psi=float(m.group(7).replace("-", "0") or 0),
                                  stall=int(m.group(8))))
    return [s for s in sessions if s["drops"] or len(s["hb"]) > 2]


def annotate(drops):
    kept, prev = 0, None
    for d in drops:
        if d["c0"] < kept:
            kept = d["c0"]
        d["new"] = d["c0"] - kept
        d["freed"] = d["c0"] - d["c1"]
        d["gain"] = d["free1"] - d["free0"]
        d["dt"] = d["t"] - prev["t"] if prev else None
        d["again"] = bool(prev and abs(d["c0"] - prev["c0"]) <= 48 * MB and d["freed"] < 128 * MB and d["dt"] is not None and d["dt"] <= 180)
        kept, prev = d["c1"], d


def pct(n, d):
    return f"{100 * n / d:.0f}%" if d else "-"


def report(path):
    sessions = load(path)
    drops = [d for s in sessions for d in s["drops"]]
    for s in sessions:
        annotate(s["drops"])
    hbs = [h for s in sessions for h in s["hb"]]
    minutes = len(hbs)                       # one heartbeat per minute of play
    print(f"\n=== {path}")
    print(f"sessions {len(sessions)}, about {minutes} min of play, {len(drops)} drops ({60 * len(drops) / max(minutes, 1):.0f}/h)")
    if not drops:
        return
    for rule in ("cache", "low", "floor"):
        ds = [d for d in drops if d["rule"] == rule]
        if not ds:
            continue
        fr = sorted(d["freed"] // MB for d in ds)
        print(f"  {rule:5s} {len(ds):3d} drops | freed MB: min {fr[0]}, median {int(st.median(fr))}, max {fr[-1]}"
              f" | under 64 MB: {sum(f < 64 for f in fr)}, under 128 MB: {sum(f < 128 for f in fr)}"
              f" | free before, MB: median {int(st.median(d['free0'] for d in ds)) // MB}, min {min(d['free0'] for d in ds) // MB}")
    small = [d for d in drops if d["freed"] < 128 * MB]
    again = [d for d in drops if d["again"]]
    print(f"  drops that freed under 128 MB: {len(small)} of {len(drops)} ({pct(len(small), len(drops))});"
          f" of all cache freed they account for {pct(sum(d['freed'] for d in small), sum(d['freed'] for d in drops))}")
    print(f"  'again' drops (same level as the drop before, little freed): {len(again)}")
    kept = sorted(d["c1"] // MB for d in drops)
    print(f"  cache left after a drop, MB: min {kept[0]}, median {int(st.median(kept))}, max {kept[-1]}")
    err = [abs(d["freed"] - d["new"]) // MB for d in drops[1:] if d["new"] > 0]
    if err:
        print(f"  'new cache' estimate against what was freed: median error {int(st.median(err))} MB, worst {max(err)} MB")
    psi = [h["psi"] for h in hbs] + [d["psi"] for d in drops]
    stall = (f"stall per minute: median {int(st.median(h['stall'] for h in hbs))} ms, max {max(h['stall'] for h in hbs)} ms;"
             f" minutes with any stall {sum(h['stall'] > 0 for h in hbs)} of {len(hbs)}") if hbs else "no status lines in this log"
    print(f"  pressure: highest psi_full10 {max(psi):.2f}; {stall}")
    lows = sorted(d["free0"] // MB for d in drops)[:5]
    print(f"  lowest free memory seen at a drop, MB: {lows}")
    if "--list" in sys.argv:
        for d in drops:
            print(f"    {d['t'] // 3600 % 24:02d}:{d['t'] % 3600 // 60:02d}:{d['t'] % 60:02d} {d['rule']:5s} free {d['free0'] // MB:5d} -> {d['free1'] // MB:5d}"
                  f"  cache {d['c0'] // MB:5d} -> {d['c1'] // MB:5d}  freed {d['freed'] // MB:5d}  new {d['new'] // MB:5d}"
                  f"  dt {d['dt'] if d['dt'] is not None else '-':>5}  psi {d['psi']:.2f}{'  again' if d['again'] else ''}")


if __name__ == "__main__":
    for p in [a for a in sys.argv[1:] if not a.startswith("--")]:
        report(p)
