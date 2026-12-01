# AYN Thor Max: what lmkd is working with

Read from the device on 2026-12-01 without root (`adb shell`): AYN Thor, 16 GB, QCS8550,
Android 13, firmware `Thor_V1.0.0.377_20260206_165408_user` (build `eng.Thor.20260206.163241`).
This file holds the numbers; what they mean is in [ANALYSIS.md](ANALYSIS.md).

## Vendor settings for lmkd

`/vendor/etc/perf/perfconfigstore.xml`, the `ro.lmk.*` entries, none of them limited to a target:

| Entry | Value | lmkd's default in the source |
|---|---|---|
| `nstrat_psi_partial_ms` | 70 | 70 |
| `nstrat_psi_complete_ms` | 70 | 70 (plain AOSP: 700) |
| `psi_scrit_complete_stall_ms` | 400 | 75 |
| `nstrat_wmark_boost_factor` | **4** | 1 |
| `nstrat_low_swap` | 10 | 10 |
| `thrashing_threshold` | 30 | 30 |
| `thrashing_decay` | 5 | 10 |
| `kill_heaviest_task_dup` | true | |
| `kill_timeout_ms_dup` | 100 | |
| `enable_preferred_apps` | true | false |
| `enable_userspace_lmk` | true | false |

`cache_percent` is not set, so it is 0: lmkd never counts file cache as free on this device.

The system properties are `ro.lmk.critical=0`, `kill_heaviest_task=true`,
`kill_timeout_ms=100`, `swap_free_low_percentage=5`, `swap_util_max=95`,
`use_minfree_levels=false`, `use_psi=true`, `ro.config.low_ram=false`.

## Zones and watermarks

`/proc/zoneinfo` with 1 GB of the Movable zone switched on (the state after a reboot,
before "plus" does anything). Pages are 4 kB.

| Zone | Managed | min | low | high | Protection |
|---|---|---|---|---|---|
| Normal | 2,856,721 pages (10.9 GB) | 3,085 | 10,798 | 18,511 | (0, 0, 8192) |
| Movable | 262,144 pages (1 GB) | 283 | 990 | 1,697 | (0, 0, 0) |

`watermark_scale_factor=27`, `min_free_kbytes=13477`, `watermark_boost_factor=0`,
`lowmem_reserve_ratio=256 32 0`. CMA: 630,784 kB in the Normal zone, none of it free.

## lmkd's line on this device

```
boost x (highest "high" + highest protection) = 4 x (18,511 + 8,192) pages = 106,812 pages = 427,248 kB (417 MB)
```

The protection value is the size of the Movable zone divided by 32 (8192 = 262,144 / 32,
from `lowmem_reserve_ratio`). So the line moves when "plus" switches the other 3 GB on.
Read from the device with all 4 GB of the Movable zone on (23:36, same day):

| Zone | Managed | min | low | high | Protection |
|---|---|---|---|---|---|
| Normal | 2,856,721 pages | 2,464 | 10,177 | 17,890 | (0, 0, 32768) |
| Movable | 1,048,576 pages (4 GB) | 904 | 3,735 | 6,566 | (0, 0, 0) |

```
4 x (17,890 + 32,768) pages = 202,632 pages = 810,528 kB (792 MB)
```

**With "plus", lmkd's line is 792 MB instead of 417 MB.**

## Free memory, total and outside the Movable zone

The first two status lines the script wrote with this measurement, the app open and a
game starting, plus on:

| Time | `MemFree` | Free outside Movable | File cache |
|---|---|---|---|
| 23:36:40 | 5,078,860 kB (4.8 GB) | 1,063,120 kB (1.0 GB) | 2.3 GB |
| 23:37:40 | 4,688,028 kB (4.5 GB) | 700,520 kB (668 MB) | 2.5 GB |

In the second line 4.5 GB is free, and the part lmkd counts during a GPU burst is already
under its 792 MB line. Most of the free memory sits in the Movable zone.

## Is the source in this folder the one AYN built?

Close, not identical. Of the kill reasons and property names found in `/system/bin/lmkd`:

- In both: `critical pressure and device is low on memory`, `device is not responding`,
  `system processes are being throttled`, `device is in compaction and low on memory`,
  the `Aggregate wmarks ... wbf_effective` and `smallest wmark breached ...
  cached_pages_considered_free` debug lines, every `ro.lmk.nstrat_*` name,
  `ro.lmk.cache_percent`, `perf_get_prop`.
- Only in the device's binary: `device is in direct reclaim and low on memory`,
  `Not killing for %s pressure event %s`,
  `Ignoring pressure since more memory is available (%ld) than watermark (%ld)`.

So AYN built from a Qualcomm tag that has at least one more kill reason (direct reclaim with
low memory) than the source kept here. Its condition is not known. The branch that the
analysis is about, and everything it uses, is present in both.
