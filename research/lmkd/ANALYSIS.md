# How lmkd decides to kill, read from its source

This is a reading of the low memory killer daemon (lmkd) that Qualcomm ships for Android 13,
done to answer one question: **what exactly has to be true at the moment lmkd closes
the game, and which of those things can a script change?**

Line numbers refer to `source/lmkd.cpp` in this folder (origin in `source/ORIGIN.md`).

Each statement below is marked with where it comes from:

- [source] read in the code in this folder
- [device] measured on the AYN Thor Max (16 GB, firmware `Thor_V1.0.0.377`)
- [reported] reported by someone else and not checked here

## 1. Is this the code that runs on the Thor?

Close, not identical. **[device]** logcat shows the kill reason
`critical pressure and device is low on memory` and kills stopping at `oom_score_adj 50`.
**[source]** that string and that limit are at lines 3695-3697. The plain AOSP Android 13
version does not contain the string at all, so the Thor runs a Qualcomm build of lmkd.
**[device]** the strings in the Thor's `/system/bin/lmkd` contain everything the branch
analysed below uses, plus three messages this source does not have, one of them a further
kill reason (`device is in direct reclaim and low on memory`). So AYN built from a nearby
Qualcomm tag with at least one more reason, whose condition is unknown. Details in
[device-thor-max.md](device-thor-max.md).

## 2. When lmkd wakes up

**[source]** lmkd registers PSI monitors with the kernel (`init_psi_monitors`, line 4295).
A monitor fires when memory stalls add up to more than a threshold inside a window:

| Level | PSI kind | Threshold variable | Default in this source | Plain AOSP 13 |
|---|---|---|---|---|
| medium | some (at least one task stalled) | `psi_partial_stall_ms` | 70 ms | 70 ms |
| critical | full (all tasks stalled) | `psi_complete_stall_ms` | **70 ms** (line 172) | **700 ms** |
| super critical | full | `psi_thresholds[3]` | 75 ms (line 150) | level does not exist |

The window is `psi_window_size_ms`, 1000 ms by default (line 144).

**[source]** After the usual Android properties are read (`update_props`, line 5136),
`update_perf_props` (line 4994) asks Qualcomm's perf HAL for its own values and stores them
over the first ones: `ro.lmk.nstrat_psi_partial_ms`, `ro.lmk.nstrat_psi_complete_ms`
(line 5096), `ro.lmk.psi_scrit_complete_stall_ms`, `ro.lmk.nstrat_wmark_boost_factor`
(line 5116), `ro.lmk.cache_percent` (line 5122) and others. This is why changing
`psi_complete_stall_ms` with `device_config` has no effect when the vendor defines the
`nstrat` value.

**[device]** On the Thor the vendor file `/vendor/etc/perf/perfconfigstore.xml` sets
complete = 70 ms, partial = 70 ms, super critical = 400 ms and the watermark boost factor
to 4. It does not set `cache_percent`, which leaves it at 0. (The first three were first
reported by reddraggone9.)

So on this device lmkd gets a "critical" event as soon as everything was stalled on memory
for 70 ms within one second.

## 3. What has to be true for the kill seen on the Thor

**[source]** All of `mp_event_psi` (line 3410) runs on every wake-up. The branch that
produces the Thor's kill reason is at line 3689:

```
level == CRITICAL  and  events != 0  and  wmark <= WMARK_HIGH
    -> CRITICAL_KILL, "critical pressure and device is low on memory", min_score_adj = 50
```

Three things, all at the same moment:

1. **A critical PSI event.** 70 ms of full stall within a second (section 2).
2. **A real event, not a poll.** `events != 0` means the kernel raised it just now. The
   follow-up polls lmkd does every 100 ms after an event do not count for this branch.
3. **The high watermark is breached.** `get_lowest_watermark` (line 3225) is asked which
   watermark free memory is under.

The third condition is the one a script can influence, so it is worth the detail:

- Free memory here is the free pages of the zones lmkd considers, minus free CMA
  pages (line 3230). Which zones those are is decided in `calc_zone_watermarks` (line
  3312): a zone is left out when the kernel's reclaim has just been skipping its pages
  (`pgskip_<zone>` in `/proc/vmstat` went up). Reclaim skips Movable pages when the memory
  is wanted for something that cannot live in the Movable zone, and GPU memory is such a
  thing. So during a GPU allocation burst only the free pages **outside the Movable zone**
  count. **[device]** this is what one captured kill looks like: 515 MB free in total, of
  which 124 MB in Normal and 390 MB in Movable.
- File cache is not counted for this branch. `should_consider_cache_free` (line 3202)
  adds a share of the file cache (`cache_percent`) only for medium events and for polls,
  never for a critical event.
- The watermark is the largest "high" watermark of those zones plus the largest lowmem
  protection (line 3359), multiplied by the boost factor: on a real event
  `wbf_effective` is set back to `wmark_boost_factor` (lines 3459-3461). During the polls
  that follow an event without a kill it is lowered again step by step.

Written out, condition 3 is:

```
free pages (without CMA)  <  wmark_boost_factor x (highest zone "high" watermark + protection)
```

**[device]** On the Thor that is `4 x (18,511 + 8,192)` pages = **417 MB** with 1 GB of the
Movable zone switched on. The protection part grows with the Movable zone: with all of it
on ("plus") the device reports `4 x (17,890 + 32,768)` pages = **792 MB**.

One side note on line 3241-3252: the three checks for min, low and high are separate `if`s
and the last one that matches wins. Being under "min" or "low" always means being under
"high" too, so the function can only answer "high" or "none". For the Thor's branch that
makes no difference (`<= WMARK_HIGH`), but branches that ask for `< WMARK_HIGH` or
`<= WMARK_LOW` (lines 3674 and 3734) cannot be reached in this version.

## 4. Who gets killed

**[source]** `find_and_kill_process` (line 3064) walks the oom_score_adj values from 1000
down to `min_score_adj`, 50 for this branch, and kills one process per wake-up. With
`ro.lmk.kill_heaviest_task=true` (**[device]**) it takes the largest process of each adj
value first. The lists it walks are lmkd's own (`procadjslot_list`), filled by the
`LMK_PROCPRIO` messages ActivityManager sends (line 1313). lmkd does not read
`/proc/<pid>/oom_score_adj`, so writing that file as root protects nothing.

**[source]** The limit drops from 50 to 0 only if `critical_stall` is set (line 3793), which
needs PSI full avg10 above `stall_limit_critical`. Its default is 100 (line 5180) and avg10
is a percentage, so with the default this never happens.

**[device]** This matches what was logged: lmkd kills background apps and the bottom-screen
launcher (adj 100 and up), logs `No processes to kill with adj score >= 50`, and only closes
the app after the restarted bottom-screen launcher takes focus and the app goes from
adj 0 to adj 50.

## 5. The other kill reasons, briefly

**[source]** In the order the code tests them (lines 3674-3781). The first one that matches
is used.

| Reason | Needs | Kills down to adj |
|---|---|---|
| `PRESSURE_AFTER_KILL` | previous wake-up killed, watermark "low" or worse (not reachable, see section 3) | 50 or 100 |
| `DIRECT_RECL_AND_THROT` | direct reclaim is being throttled | 0 |
| `CRITICAL_KILL` | critical event, high watermark breached | 50 |
| `NOT_RESPONDING` | super critical event, high watermark breached | 0 |
| `LOW_SWAP_AND_THRASHING` | free swap under `swap_free_low_percentage`, thrashing over the limit | 0 or 201 |
| `LOW_MEM_AND_SWAP` | swap low, high watermark breached | 0 or 201 |
| `LOW_MEM_AND_SWAP_UTIL` | swap utilisation over `swap_util_max` and a watermark below "high" (not reachable, see section 3) | 0 |
| `LOW_MEM_AND_THRASHING` | high watermark breached, thrashing over `thrashing_limit` | 100 |
| `DIRECT_RECL_AND_THRASHING` | direct reclaim, thrashing over the limit | 201 |
| `LOW_FILECACHE_AFTER_THRASHING` | after a thrashing kill, file cache under `filecache_min_kb` | 201 |
| `COMPACTION` | memory compaction running, high watermark breached | 100 |

"Thrashing" is the share of the file cache that had to be read back in (refaults) within
the last second (lines 3621-3647). **[device]** it stayed at 0 to 3 % against a limit of
30 % in every captured kill, so the thrashing reasons were not involved.

Two of these matter for a script that drops caches:

- `NOT_RESPONDING` kills down to adj 0, which would close the app even without the
  second-screen handoff. It needs a super critical event (400 ms of full stall on the
  Thor, **[reported]**).
- `LOW_FILECACHE_AFTER_THRASHING` is the one reason that punishes a small file cache.
  It only arms after a thrashing kill, and `filecache_min_kb` is 0 by default (line 5179),
  which switches it off. Whether the Thor sets it is not known.

## 6. What this means for the script

1. **Two things must coincide for the Thor's kill: a 70 ms stall and free memory under the
   boosted high watermark.** The script has worked on the first one only: with a small
   cache, reclaim is cheap and the stall stays short. **[device]** that is why it helps
   even when free memory sits at 0.3 GB for minutes.
2. **The second one gives a number to aim for.** If the free memory lmkd counts is above
   its line when a stall happens, the `CRITICAL_KILL` branch does not fire at all. The
   line can be read on every device: the watermarks from `/proc/zoneinfo`, the boost
   factor from the vendor's perf configuration. On the Thor it is 417 MB, and the script's
   "floor" limit, found by trying, is 384 MB. So until now the script's most eager rule
   only started once free memory was already under lmkd's line.
3. **Total free memory is the wrong number to watch during loading.** What counts then is
   the free memory outside the Movable zone, and the script has only ever looked at
   `MemFree`. From 8.0 on it logs both, and lmkd's line, without acting on them yet.
   **[device]** the first two such lines already show the gap: 4.5 GB free in total, 668 MB
   of it outside the Movable zone, under the line, while the script did nothing because
   by its rules 4.5 GB free is plenty. Applying the rules to the free memory outside
   Movable is the obvious thing to try next. It is not in 8.0, because it changes when
   the script drops and there was no session to try it in.
4. **"plus" has a cost that was not known.** Switching the rest of the Movable zone on
   gives the game more memory, and it raises lmkd's line from 417 to 792 MB, because
   protection is the Movable zone's size divided by 32. All sessions without a kill were
   played with plus, so it is clearly not fatal; whether the game would do better or worse
   without it has not been measured.
5. **Dropping the cache does not make lmkd more eager.** On the Thor cache is never counted
   as free (`cache_percent` is 0), so a smaller cache takes nothing away from the
   watermark check.
6. **What the script cannot do:** change who lmkd picks (section 4), or the thresholds
   (section 2) without replacing vendor configuration, which this project does not do.

## 7. What is still missing

- How the free memory outside the Movable zone moves over a whole session (`normal_free`
  in the log's status and drop lines). So far there are two lines of it.
- A session with the rules applied to that number instead of `MemFree`.
- The same numbers from an 8 GB and a 12 GB device. `dropcache_report.sh` puts the zones,
  watermarks and vendor settings into its report, so one report from such a device is
  enough to work out its line.
- The condition of the extra kill reason in AYN's build (section 1).
