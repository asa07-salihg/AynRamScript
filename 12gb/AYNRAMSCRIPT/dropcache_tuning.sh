# dropcache_tuning.sh - 12 GB package
#
# Every number the script decides with is in this file. The four limits that depend on
# the amount of RAM are the measured 16 GB values times 3/4. Nobody has measured them on
# a 12 GB device yet: they are a starting point, and reports are welcome.
#
# This file is part of the script. To change a limit on your own device, the easier and
# safer place is dropcache.conf (see dropcache.conf.example).

TUNING=12gb

# --- When to drop the cache (kB; 1 GB = 1048576 kB) ----------------------------------
# "free" is MemFree. "new cache" is the file cache that has built up since the last drop.
HIGH_KB=1966080        # rule "cache": free is below 1.875 GB ...
CAP_KB=589824          #               ... and more than 576 MB of new cache is there
LOW_KB=786432          # rule "low":   free is below 768 MB ...
LOW_NEW_KB=131072      #               ... and at least 128 MB of new cache is there
FLOOR_KB=294912        # rule "floor": free is below 288 MB ...
FLOOR_NEW_KB=65536     #               ... and at least 64 MB of new cache is there

# --- Timing --------------------------------------------------------------------------
POLL=3                 # seconds between checks while a watched app is open
FAST_POLL=3            # the same while free memory is below LOW_KB. Loading can use several
                       # hundred MB per second, so 1 reacts sooner; that is optional
                       # because it has only had one short session on a device.
IDLE_POLL=30           # seconds between checks while no watched app is open
RECHECK=20             # look the app's process up again every 20 checks
LOW_GAP=6              # seconds to leave between two "low" drops
FALLBACK=120           # rule "floor": after 2 minutes without a drop, drop once anyway
HEARTBEAT=60           # seconds between two status lines in the log (0 = none)
LOGMAX=204800          # the log is cut back to its newer half above ~200 KB

# --- Files that are read back in (optional) ---------------------------------------------
# With a value such as 131072 (128 MB): when a drop frees less than that and the cache
# then climbs back to where it was, the same files were read in again, and they are left
# alone instead of being dropped every half minute. 0 switches this off, which is how
# every session on a device so far was played but one.
REREAD_KB=0

# tune: called once at start, after the RAM size ($ram_kb) has been read.
# Sets $limits (named in the log) and $tune_note (a warning for the log, or empty).
tune() {
  limits=$TUNING
  tune_note=
  # a 12 GB device reports about 11.5 million kB
  if [ "$ram_kb" -ge 14000000 ]; then
    tune_note="these limits are for 12 GB of RAM and this device has more: use the 16gb or auto package"
  elif [ "$ram_kb" -gt 0 ] && [ "$ram_kb" -lt 10000000 ]; then
    tune_note="these limits are for 12 GB of RAM and this device has less: use the 8gb or auto package"
  fi
}
