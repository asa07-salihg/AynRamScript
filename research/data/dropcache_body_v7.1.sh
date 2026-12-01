#!/system/bin/sh
# dropcache v7.1 - AYN Thor + DroidDeck: keeps the page cache from piling up during games.
# Start: run dropcache_run.sh with Settings > Handheld Settings > Run Script (as Root).
# Runs until reboot, or until /data/local/tmp/dropcache_stop exists.
# Only action: "echo 1 > /proc/sys/vm/drop_caches" = drop CLEAN page cache only
# (non-destructive, no sync, no settings changed). Only acts while DroidDeck runs.
# Writes only its log and a lock folder in /data/local/tmp.

DIR=/data/local/tmp
LOG=$DIR/dropcache_log.txt
STOP=$DIR/dropcache_stop
LOCKD=$DIR/dropcache.lock
APP=com.droiddeck.launcher
MEMINFO=/proc/meminfo
DROPF=/proc/sys/vm/drop_caches
PROCD=/proc
PSIF=/proc/pressure/memory
MEMSYS=/sys/devices/system/memory

CAP_KB=786432      # drop when ~768 MB of new file cache has built up (and MemFree < 2.5 GB)
HIGH_KB=2621440    # the cache cap only applies while MemFree < 2.5 GB
LOW_KB=1048576     # MemFree < 1 GB      -> drop now (unless the cache is already gone)
FLOOR_KB=393216    # MemFree < 384 MB    -> drop sooner: back-off ends if 128 MB more was used
USED_KB=262144     # back-off ends early if 256 MB more was used since the last drop
WEAK_KB=65536      # a drop is "weak" if it frees < 64 MB or MemFree stays < LOW_KB
BACKOFF=20         # s to wait after a weak drop; doubles on each weak drop ...
BACKOFF_MAX=120    # ... up to 2 minutes, resets after a useful drop
POLL=3             # s between checks while DroidDeck runs
IDLE_POLL=30       # s between checks while it does not
RECHECK=20         # re-verify the DroidDeck pid every 20 checks
LOGMAX=204800      # keep the log under ~200 KB
HB=60              # while DroidDeck runs: one status line per minute (0 = off)
# Optional (default off): when DroidDeck starts, bring offline memory blocks online as Movable,
# the same operation Qualcomm's mem-offline driver does under pressure, just earlier.
# Enable by starting with ONLINE_MOVABLE=1 (see dropcache_run_plus.sh). Undone by a reboot.
ONLINE_MOVABLE=${ONLINE_MOVABLE:-0}

nap() { sleep "$1"; }                                         # HOOK:nap
dropnow() { echo 1 > "$DROPF"; }                              # HOOK:drop
stamp() { date '+%m-%d %T'; }                                 # HOOK:stamp
findapp() { set -- $(pidof "$APP" 2>/dev/null); apid=$1; }    # HOOK:findapp

log() {
  echo "$(stamp) $*" >> "$LOG"
  chmod 644 "$LOG" 2>/dev/null
  if [ "$(wc -c < "$LOG" 2>/dev/null)" -gt $LOGMAX ] 2>/dev/null; then
    tail -c $((LOGMAX / 2)) "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
  fi
}

# Reads MemFree and the file LRU size with shell builtins only (no extra processes).
readmem() {
  free=; filelru=0
  [ -r "$MEMINFO" ] || return 1
  while read -r k v rest; do
    case $k in
      MemFree:) free=$v ;;
      'Active(file):'|'Inactive(file):') filelru=$((filelru + v)) ;;
    esac
  done < "$MEMINFO"
  case $free in ''|*[!0-9]*) return 1 ;; esac
  return 0
}

# Reads memory PSI: full avg10 (%) and the total full-stall time (microseconds), builtins only.
readpsi() {
  pfull=-; ptot=0
  [ -r "$PSIF" ] || return 1
  while read -r kind a10 a60 a300 tot; do
    case $kind in
      full) pfull=${a10#avg10=}; ptot=${tot#total=} ;;
    esac
  done < "$PSIF"
  case $ptot in ''|*[!0-9]*) ptot=0 ;; esac
  return 0
}

# Counts offline memory blocks (read-only, builtins only) -> $segoff
countoff() {
  segoff=0
  for d in "$MEMSYS"/memory*; do
    [ -r "$d/state" ] || continue
    read -r st < "$d/state"
    [ "$st" = offline ] && segoff=$((segoff + 1))
  done
}

# Brings offline blocks that may be Movable online as Movable -> $onl (count)
onlinemovable() {
  onl=0
  for d in "$MEMSYS"/memory*; do
    [ -r "$d/state" ] || continue
    read -r st < "$d/state"
    [ "$st" = offline ] || continue
    vz=
    [ -r "$d/valid_zones" ] && read -r vz < "$d/valid_zones"
    case " $vz " in *" Movable "*) ;; *) continue ;; esac
    if echo online_movable > "$d/state" 2>/dev/null; then onl=$((onl + 1)); fi
  done
}

# --- single instance (atomic lock; a stale lock from before a reboot is replaced) ---
if ! mkdir "$LOCKD" 2>/dev/null; then
  old=
  [ -r "$LOCKD/pid" ] && read -r old < "$LOCKD/pid"
  if [ -n "$old" ] && [ -r "/proc/$old/cmdline" ] && grep -q dropcache_body "/proc/$old/cmdline" 2>/dev/null; then
    log "already running (pid $old), not starting again"
    exit 0
  fi
  rm -rf "$LOCKD"
  mkdir "$LOCKD" 2>/dev/null || exit 0
fi
echo $$ > "$LOCKD/pid"
chmod 777 "$LOCKD" 2>/dev/null; chmod 666 "$LOCKD/pid" 2>/dev/null   # so adb can clean it up
trap 'rm -rf "$LOCKD"' EXIT
trap 'exit 0' INT TERM HUP
rm -f "$STOP"
countoff
log "start v7.1 uid=$(id -u) pid=$$ sh=${KSH_VERSION:-unknown} offline_blocks=$segoff online_movable=$ONLINE_MOVABLE"

apid=; last=-100000; lastafter=0; weak=0; n=0; failed=0; base=0; bo=$BACKOFF
lasthb=-100000; hbtot=0; drops=0; seen=
while :; do
  if [ -f "$STOP" ]; then
    log "stopped"
    break
  fi
  n=$((n + 1))
  if [ $((n % RECHECK)) -eq 0 ]; then apid=; fi
  if [ -z "$apid" ] || [ ! -d "$PROCD/$apid" ]; then
    findapp
  fi
  if [ -z "$apid" ]; then
    seen=
    nap $IDLE_POLL
    continue
  fi
  if [ "$seen" != "$apid" ]; then           # DroidDeck (re)started
    seen=$apid
    if [ "$ONLINE_MOVABLE" = 1 ]; then
      onlinemovable
      countoff
      log "DroidDeck started (pid $apid): onlined $onl blocks as Movable, offline now $segoff"
    fi
  fi
  if readmem; then
    now=${SECONDS:-$(date +%s)}                               # HOOK:now
    before=$free; lru=$filelru; why=
    # file cache built up since the last drop (base = what a drop could not free last time;
    # it follows the file cache down if mapped files are released)
    [ $lru -lt $base ] && base=$lru
    grown=$((lru - base))
    if [ $before -lt $FLOOR_KB ] && { [ $weak -eq 0 ] || [ $((now - last)) -ge $bo ] || [ $before -lt $((lastafter - USED_KB / 2)) ]; }; then
      why=floor
    elif [ $before -lt $HIGH_KB ] && [ $grown -gt $CAP_KB ]; then
      why=cache
    elif [ $before -lt $LOW_KB ]; then
      if [ $weak -eq 0 ] || [ $((now - last)) -ge $bo ] || [ $before -lt $((lastafter - USED_KB)) ]; then
        why=low
      fi
    fi
    if [ $HB -gt 0 ] && [ $((now - lasthb)) -ge $HB ]; then
      readpsi
      countoff
      stallms=$(( (ptot - hbtot) / 1000 ))
      [ $hbtot -eq 0 ] && stallms=0
      log "hb free ${before}kB filecache ${lru}kB psi_full10 ${pfull} stall ${stallms}ms drops ${drops} offline_blocks ${segoff}"
      lasthb=$now; hbtot=$ptot
    fi
    if [ -n "$why" ]; then
      if dropnow 2>/dev/null; then
        failed=0
        readmem || free=$before
        gain=$((free - before))
        if [ $gain -lt $WEAK_KB ] || [ $free -lt $LOW_KB ]; then
          if [ $weak -eq 1 ]; then
            bo=$((bo * 2)); [ $bo -gt $BACKOFF_MAX ] && bo=$BACKOFF_MAX
          fi
          weak=1
        else
          weak=0; bo=$BACKOFF
        fi
        base=$filelru; last=$now; lastafter=$free; drops=$((drops + 1))
        readpsi
        log "drop($why): free ${before}kB -> ${free}kB  filecache ${lru}kB -> ${filelru}kB  psi_full10 ${pfull}"
      else
        failed=$((failed + 1))
        log "drop failed ($failed)"
        if [ $failed -ge 3 ]; then
          log "giving up: cannot write $DROPF"
          break
        fi
        nap 60
      fi
    fi
  fi
  nap $POLL
done
