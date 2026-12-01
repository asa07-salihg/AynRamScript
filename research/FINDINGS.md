# What the real logs showed

Everything here is counted from logs the script wrote on an AYN Thor Max (16 GB) while
the game UNBEATABLE was played. The numbers come from `analyze_logs.py`:

```
python3 research/analyze_logs.py research/data/real_v7plus_1107.txt research/data/real_v72_1201.txt
```

| Log | Script | Play time | Drops |
|---|---|---|---|
| `data/real_v7plus_1107.txt` (2026-11-28) | version 7, plus | 108 min | 127 (71 per hour) |
| `data/real_v72_1201.txt` (2026-12-01) | version 7.2, plus | 63 min over 5 app starts | 38 (36 per hour) |

Android closed the app for low memory in neither. On 12-01 the exit records show one
`LOW_MEMORY` at 19:11:59, before the script was started at 19:22:36, and only user force
stops after that.

## The sessions as charts

Drawn by `make_charts.py` straight from the three logs, with the minutes since the first
line of each log along the bottom. "In use" is everything that is neither free nor file
cache. The charts count a GB as 1000^3 bytes, so the device has 16.0.

The dashed line is not from a log. Without the script the game was closed when the RAM
display in AYN's own panel showed about 11 GB in use. That was read by eye on the device,
and the panel may not count "in use" exactly the way these charts do.

![28 November, version 7 with plus](charts/session_1128_v7.svg)

![1 December, version 7.2 with plus](charts/session_1201_v72.svg)

![1 December, version 8.0 with plus and both options on](charts/session_1201_v80.svg)

The gaps on 1 December are the times the app was closed. The 13 minute log of version 1
(`data/real_v1_0741.txt`) only has one line per drop and is not charted.

## 1. The 7.2 rules do on the device what the replay predicted

7.2 changed when the "low" and "floor" rules fire: only when enough new cache has built up
to be worth dropping. That had been checked by replaying the 11-28 log. The 12-01 log is
the first real session with those rules:

| | version 7 (11-28) | version 7.2 (12-01) |
|---|---|---|
| Drops per hour | 71 | 36 |
| Drops that freed under 128 MB | 87 of 127 (69 %) | 7 of 38 (18 %) |
| Share of all freed cache that came from those small drops | 7 % | 1 % |
| Highest memory pressure (PSI full, 10 s average) | 0.36 % | 0.55 % |
| Longest stall within one minute | 86 ms | 83 ms |

Half the drops, and what went away was the part that freed almost nothing. Pressure stayed
in the same range.

Two more things held in both logs: the script's estimate of "new cache" matched what a
drop then freed (median error 0 and 24 MB), and a drop always left 1.2 to 1.7 GB of cache
behind, which is program code in use.

## 2. The script sometimes reacted late

Drops that happened when free memory was already under the 384 MB floor although more than
256 MB of droppable cache was there:

- 11-28: 13 times in 108 min
- 12-01: 4 times in 63 min, at 19:26:46, 19:41:25, 19:46:06 and 19:46:24

The clearest one is 19:41:25. A minute earlier free memory was 673 MB with 122 MB of new
cache, just under the 128 MB the "low" rule asks for. When the script looked again, free
memory was at **70 MB** and 605 MB of new cache had appeared. All of that happened between
two checks, which were 3 seconds apart.

**Option in 8.0:** with `FAST_POLL=1` the script checks every second, instead of every 3,
while free memory is under the "low" limit. The rules themselves are the same; they are
just asked more often when it matters. It is off by default (section 6).

## 3. The same files were dropped again and again

12-01, 19:43:00 to 19:44:53, free memory around 350 MB:

| Time | Cache before | Cache after | Freed |
|---|---|---|---|
| 19:43:00 | 1411 MB | 1352 MB | 58 MB |
| 19:43:30 | 1420 MB | 1353 MB | 67 MB |
| 19:44:04 | 1419 MB | 1353 MB | 66 MB |
| 19:44:53 | 1419 MB | 1354 MB | 65 MB |

Each drop frees about 66 MB, and half a minute later the cache is back at exactly the same
level. Those are files the game is using: it reads them in again, the script drops them
again. Free memory gained nothing from it (382, 346, 345, 211 MB before the drops), and
every round cost a read from storage. In the 11-28 log, under the version 7 rules, this
pattern accounts for 63 of the 127 drops.

**Option in 8.0:** with `REREAD_MB=128`, when a drop freed less than 128 MB and the cache
then climbs back to where it was, those files are counted as kept and do not trigger
another drop. It is off by default (section 6). New
cache on top of them is dropped as before, and so is everything when the 2-minute fallback
of the "floor" rule comes up.

## 4. What was left alone

**The six limits.** There is nothing in the logs to tune them against. The script was never
running when Android closed the game, so no value can be shown to be safer than another;
only wasted drops and late reactions can be counted, and sections 2 and 3 deal with those.
Four of them have 171 minutes of play behind them and the two "new cache" amounts have
63. Replacing them with numbers that have none would not be an improvement.

**Dropping the old cache when the app starts.** The first drop after an app start is the
largest one, 1.7 to 5.2 GB, because it removes the cache from before the game. It comes in
the middle of loading. Pressure at that drop was 0.14 % once and 0.00 % five times, so the
logs do not show that this hurts. Not changed.

## 5. As shipped, 8.0 decides like 7.2

Both options are off in `dropcache_tuning.sh` (`FAST_POLL=3`, `REREAD_KB=0`).
`compare_72.py` runs simulated sessions through 7.2 (`data/dropcache_body_v7.2.sh`) and through 8.0 as
shipped: 8 of 8 sessions gave the same drops, line for line.

The simulation in this folder cannot judge the two options. Its sessions do not contain
the re-read pattern or bursts shorter than a check, so it shows no difference with them on.
What speaks for them is sections 2 and 3, and the behaviour tests that rebuild both
situations (`tests/test_dropcache.py`, tests F1, F2, R1, R2). Their only time on a device
is the session in section 6.

## 6. The first session with 8.0

`data/real_v80_1201.txt`: 2026-12-01, 23:00 to 23:15, the 16gb package with plus and with
both options on. 15 minutes
from a cold start of the game, 12 drops, no kill (the exit record is a user force stop).

- The session is too short and too loading-heavy to compare its drops per hour with the
  earlier logs.
- The re-read pattern of section 3 did not come up, so that option was not exercised.
- Twice a drop was followed by another one 4 to 5 seconds later (23:09:39 and 23:09:43,
  23:14:15 and 23:14:20). The second pair has the highest pressure of the session
  (0.36 % and 0.24 %). The 7.2 logs have the same pairs, 3 seconds apart.
- The highest stall, 94 ms in a minute, came at 23:02, before the first drop, with more
  than 3 GB free.

Stutter was noticeable in places and, rarely, small graphical glitches. The log
cannot say where they came from. What a cache drop can cause is stutter: files the game
still uses are thrown away with the rest and have to be read again, and between one
drop and the next in this session 80 to 500 MB of cache came back. A drop cannot corrupt what
is drawn; at most something shows up late. Whether 7.2 felt the same was not noted at the
time, so it is not known whether 8.0's faster checks changed anything here.

No second session could be played to compare, so the two options were taken out of the
defaults: what ships is what was played for 171 minutes. They stay available in
`dropcache.conf`, and the script now logs the storage pressure (`io_some10`) once a minute,
so that a later comparison has something to look at.

## 7. lmkd's own line, measured

Reading lmkd's source ([lmkd/ANALYSIS.md](lmkd/ANALYSIS.md)) shows that the kill seen on
the Thor needs two things at once: 70 ms of stall, and free memory under a line that the
vendor's settings and the kernel's watermarks define. On the Thor that line is 417 MB
([lmkd/device-thor-max.md](lmkd/device-thor-max.md)), and during loading it is compared
with the free memory outside the Movable zone, not with all free memory.

Against that, the logs say:

- The "floor" limit, 384 MB, is just under the line. The script's most eager rule starts
  when the watermark condition is already met.
- Free memory was under 417 MB for minutes at a time in every session (for example 23:11
  to 23:14 in the 8.0 session, 19:43 to 19:46 and 19:54 to 19:56 on 12-01) and nothing was
  killed. In those minutes the stall stayed at 33 ms per minute or less. With a small cache the
  second condition alone does not kill.

So the stall is what decides, and keeping the cache small is what keeps it short. That is
an argument for the script as it is, and not yet one for other limits.

The script never measured the free memory outside the Movable zone. The final 8.0 build
does, and its first two status lines on the device, with a game starting, read:

| Time | `MemFree` | Free outside Movable | lmkd's line with plus |
|---|---|---|---|
| 23:36:40 | 4.8 GB | 1.0 GB | 792 MB |
| 23:37:40 | 4.5 GB | 668 MB | 792 MB |

With 4.5 GB free the script does nothing, since none of its rules apply above 2.5 GB. Yet
the part of that memory lmkd counts during a GPU burst is already under its line. It fits
the one observation the cache did not explain: the highest stall of all logs, 94 ms in a
minute, at 23:02 with more than 3 GB free and before the first drop.

Two lines are not a basis for new limits, but they point at the next thing to try: apply
the rules to the free memory outside the Movable zone instead of `MemFree`. That would
make the script act earlier at the start of a session. It is not in 8.0 because it changes
when the script drops, and there was no session to try it in. The 12 and 8 GB packages
should be looked at when one report from such a device shows its line.
