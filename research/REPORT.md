# Simulation and test report for version 7.2 (AYN Thor Max, UNBEATABLE)

This report was written for 7.2. Version 8.0 kept its drop rules, so the results still describe the 16gb package as shipped (see [FINDINGS.md](FINDINGS.md)). The behaviour tests it mentions are now `tests/test_dropcache.py`, and cover more than the 28 cases listed here.

## Model
`model.py` is a model of the Thor's memory behaviour, tuned to our measurements. It is not a copy of the real kernel.
- Zones: Normal zone 10.9 GB. Movable zone 1 GB, plus 3 × 1 GB that Qualcomm brings online under pressure.
- Allocations: GPU (KGSL) allocations can only use the Normal zone. Reclaim gets slower as the file cache grows.
- lmkd: when PSI full is ≥ 700 ms per second, lmkd kills processes starting from the highest adj (kill_heaviest rule).
- Second screen: when the bottom-screen launcher is killed, the app's adj drops from 0 to 50.
- Workload: taken from the timeline of a real session that started at 07:41.

Calibration (no script / v1):
- With no script, 57/60 sessions are killed by lmkd; with v1, 0/60.
- Free / available / cache at the Press F screen: model 0.82 / 7.4 / 6.9 GB, real 0.2-0.25 / 6.7 / 6.3 GB.
- Small drops during gameplay: model 15 MB, real 10-20 MB.

Confirmed from the lmkd source:
- Victim selection: lmkd picks victims from its own adj list (`procadjslot_list`) and does not read `/proc/<pid>/oom_score_adj` back. Changing that file with root does nothing.
- Watermarks: several kill reasons depend directly on watermarks (LOW_MEM, LOW_MEM_AND_THRASHING, and others). Raising `watermark_scale_factor` or `min_free_kbytes` could make lmkd kill more often, so those settings are not recommended.

## Behaviour tests (`tests/test_dropcache.py`)
The real script passed 25/25 tests under mksh and dash. This includes 3 tests added in v7: Movable onlining is off by default; when on, it only onlines blocks that can be Movable, does not fight the driver, and runs again when the app restarts.

Covered cases:
- Idling, and the app starting later
- Sudden spikes, back-off, and breaking the back-off on fast consumption
- Stop file, double start, stale lock
- drop_caches not writable, corrupt meminfo
- Log size limit, clock jump after sleep
- The app restarting, PID reused by another process
- Cache cap and telling mapped files apart
- Telemetry lines, clean exit on SIGTERM

## Sensitivity analysis (`sens.py`, `results_sensitivity.txt`)
30 combinations of the uncertain model constants were sampled (Latin hypercube):
- C0, C1, K0, KS, CF
- How long the app stays at adj 50
- Watermark scale
- Amount of frequently re-read files (hot set)
- lmkd minimum adj: 0 or 50

24 combinations reproduce the observations (frequent kills without a script, survival with v1). In those:
- v1: 0/360 (spike ×1.0) and 0/360 (×1.25)
- Current script: 0/360 and 0/360
- Drops per session: 32-47 with v1, 7-9 with the current script.

## Parameter sweep (`sweep.py`, `results_sweep.txt`; 60 sessions, Wilson 95% confidence interval)
- HIGH = 1.5 GB is clearly worse: 3/60 at ×1.25.
- With HIGH ≥ 2 GB, all CAP values are statistically indistinguishable.
- Chosen setting: CAP = 768 MB, HIGH = 2.5 GB, POLL = 3 s.
  - Crashes: 0/60 at ×1.25 and 4/60 at ×1.5, vs 1/60 and 5/60 for v1.
  - 32 drops per hour, vs 92-154 for v1.
- POLL = 2 and POLL = 5 were not better.

## Hard scenarios (`scen.py`, `results_scenarios.txt`; 40 sessions per scenario)
| Scenario | No script | v1 | Current | Drops/hour (v1 / current) |
|---|---|---|---|---|
| Normal session | 40/40 | 0/40 | 0/40 | 165 / 31 |
| Background download, 20 MB/s | 40/40 | 0/40 | 0/40 | 168 / 91 |
| Background download, 60 MB/s | 40/40 | 0/40 | 0/40 | 229 / 207 |
| The app closed and reopened | 37/40 | 0/40 | 0/40 | 64 / 27 |
| 10 min sleep + scene reload | 39/40 | 0/40 | 0/40 | 288 / 15 |
| 3 GB offline at start | 37/40 | 0/40 | 0/40 | 203 / 36 |
| 3 GB online at start | 39/40 | 0/40 | 0/40 | 15 / 19 |
| Spike ×1.25 + download | 40/40 | 1/40 | 0/40 | 121 / 89 |

4-hour session: 28 drops (about 7 per hour), 22 KB log file.

## Power use (estimate)
- The app closed: a single check every 30 seconds.
- While playing: a read with shell builtins and one `sleep` every 3 seconds, plus one status line per minute. That is about 1.8 thousand process starts per hour, vs 4.2-4.7 thousand for v1.
- No `sync` at all.

## Known limits
- The model is a calibrated approximation; final validation has to come from real session logs.
- With spikes 50% larger than measured, every script crashes about 7% of the time. At that point the memory is genuinely exhausted.
- During heavy downloads the number of drops goes up (around 200 per hour).

## v7 additions

### drop_caches duration (`drop_benchmark.sh`, measured on the test machine)
| Cache | Files | Time |
|---|---|---|
| 256 MB | 1 | 8 ms |
| 1 GB | 1 | 11 ms |
| 2 GB | 1 | 16 ms |
| 3 GB | 1 | 19 ms |
| 1 GB | 1000 | 30 ms |
| 4 GB | 4000 | 106 ms |

Roughly 5 ms + 4-5 ms per GB + 25 µs per file. On the Thor it may take a few times longer. The time is spent in the script's own thread; the game is only affected if there is lock contention. The first big drop (several GB) can still cause a short stutter during loading.

### Fitting the model to a real log (`fit.py`, `data/real_v1_0741.txt`)
All 137 drop lines of the 07:41 session were used. The best fit came from these assumptions:
- Only 1 GB of the 3 GB is online, and no further segment comes online during the session.
- After the story-mode load, the game holds about 1.2 GB more memory.

Model and real log side by side:
| Measure | Model | Real |
|---|---|---|
| Free-memory plateaus (MB) | 1209 / 931 / 647 | 1151 / 957 / 712 |
| Number of drops | 139 | 137 |
| Median gain of small drops | 12 MB | 12 MB |

Conclusion: in the real session the memory was close to genuinely running out. Free memory was around 0.7 GB and there was no cache left to drop.

### Results in the fitted world (`fitted.py`, `results_fitted_world.txt`)
Crashes out of 60 sessions:

| | v1 | v7 | v7 + Movable onlining |
|---|---|---|---|
| Qualcomm onlines under pressure, ×1.0 / ×1.25 / ×1.5 | 0 / 7 / 14 | 0 / 5 / 17 | **0 / 0 / 2** |
| Qualcomm never onlines, ×1.0 / ×1.25 / ×1.5 | 20 / 40 / 52 | 19 / 38 / 49 | **0 / 0 / 2** |

Drops per hour: 343-513 with v1, 63-164 with v7, 21-29 with Movable onlining.

Crash forensics: in the world where Qualcomm never onlines, when v1 and v7 crashed there was 0-1 MB of droppable cache left. Those crashes were genuine memory exhaustion that no cache script could have prevented.

In the general worlds (40 sessions), at spike ×1.5: v7 4/40, v7 + Movable onlining 0/40 crashes. Background app kills also drop to almost zero.

### Risks of Movable onlining (why it is optional)
- Same path as the driver: Qualcomm's driver listens to memory hotplug notifications and manages DDR self-refresh accordingly. Onlining through sysfs goes through the same notification path.
- Possible BUG option: the kernel may have been built with the "BUG when hardware onlining fails" option. In that case a failure would reboot the device.
- Standby battery: resolved. The concern was that blocks onlined by the script might stay online during sleep. On the real device, shortly after the app closed, the driver switched those blocks off again by itself (16/24 blocks).
- Reboot: a reboot puts everything back.
- Not modelled: the model does not include these side effects, only the effect on crashes and drops.

## v7.2 (tuned with real device data)

### Real session: 28 Nov, 11:07-12:55, v7 + Movable onlining (`data/real_v7plus_1107.txt`)
- 1 h 48 min, a whole chapter played. No LOW_MEMORY; exit-info only shows the player's own force stops.
- `offline_blocks` stayed at 0 for the whole session; Qualcomm did not switch the onlined blocks off during play.
- `psi_full10` peaked at 0.36%, and the stall time per minute peaked at 86 ms.
- 127 drops (about 71 per hour). 80 of them freed less than 64 MB (median 17 MB).
- Between 12:50 and 12:55 the "floor" rule made about 50 pointless drops.

### Finding: "cache built up since the last drop" predicts what a drop will free
| Estimated build-up | Drops | Actually dropped (median) |
|---|---|---|
| under 64 MB | 80 | 17 MB |
| 64-128 MB | 6 | 77 MB |
| 128-256 MB | 5 | 178 MB |
| over 256 MB | 35 | 570 MB |

### v7.2 changes
- "low" rule (free memory under 1 GB): drops only if at least 128 MB of new cache has built up, and at least 6 seconds apart.
- "floor" rule (free memory under 384 MB): drops if at least 64 MB has built up. As a fallback, if nothing has been dropped for 2 minutes it drops once regardless.
- Single function: the program runs as one function, so replacing the file while the script runs no longer affects how it exits.
- Stop delay (correction): the "still running for minutes after stop" observations were caused by a faulty status check, not by the script. Windows PowerShell 5.1 strips double quotes from adb arguments, so `[ -n "$p" ]` became `[ -n ]`, which is always true. The check now uses `grep -q dropcache_body /proc/${p:-x}/cmdline` with no double quotes.
- Replay: replaying the real session through the v7.2 rules gives 42 drops instead of 127 (23 per hour instead of 71). The skipped drops freed a median of 17 MB and at most 110 MB.

### Safety checks
- Tests: 28/28 passed under mksh and dash. New tests T5, T23 and T25 cover not dropping for the game's own memory use, no "floor" storm, and replacing the file while running.
- Simulation (`results_v72_vs_v71.txt`, `results_v72_fitted.txt`):
  - v7.2 and v7.1 gave the same crash rates.
  - With Movable onlining: 0 crashes in 40 sessions at spikes ×1.0 / ×1.25 / ×1.5, in the fitted world, both when Qualcomm onlines and when it doesn't.
- Limit of the simulation: it does not produce the small drops seen on the device (all drops in the model come from the "cache" rule). The reduction in drop count is therefore shown with the real log, not the simulation.
