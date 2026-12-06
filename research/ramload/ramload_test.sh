# Synthetic GPU-like memory load test. Run through the one-line files next to it.
#   check     can the helper run here at all (takes 1 GB for 3 seconds)
#   movable   parked RAM switched on as Movable (what plus does), then the load
#   normal    parked RAM switched on as Normal, then the load
# Background apps may be closed by Android during the load. A reboot undoes "normal".
D=/sdcard/Download/AYNRAMSCRIPT
M=/sys/devices/system/memory
BIN=/data/local/tmp/ramload
TARGET=${2:-6000}
OUT=$D/ramload_$1.txt

zones() { grep -e '^Node' -e 'pages free' -e ' present' /proc/zoneinfo | grep -A2 -e Normal -e Movable | sed 's/^/  /'; }
parked() { off=; for b in $M/memory*; do [ "$(cat $b/state)" = offline ] && off="$off ${b##*/memory}"; done; echo "  parked blocks:${off:- none}"; }
online_parked() {
  n=0
  for b in $M/memory*; do
    [ "$(cat $b/state)" = offline ] || continue
    case $(cat $b/valid_zones) in *"$2"*) ;; *) continue ;; esac
    echo "$1" > $b/state 2>/dev/null && n=$((n + 1))
  done
  echo "  switched on $n blocks with $1"
}

{
echo "== $1 $(date '+%Y-%m-%d %H:%M:%S')"
cp $D/ramload $BIN && chmod 755 $BIN || echo "  could not install the helper"
parked; zones
case $1 in
  check)   $BIN 1024 3 64 200 ;;
  movable) online_parked online_movable Movable; parked; zones; start=$(date '+%m-%d %H:%M:%S'); $BIN $TARGET 20 64 200 ;;
  normal)  online_parked online_kernel Normal;  parked; zones; start=$(date '+%m-%d %H:%M:%S'); $BIN $TARGET 20 64 200 ;;
esac
echo "  exit code $?"
if [ -n "$start" ]; then
  echo "  apps Android closed since $start:"
  logcat -d -v time -b main,events 2>/dev/null | grep -i -e 'lowmemorykiller' -e 'am_kill' | awk -v s="$start" '($1 " " $2) >= s' | sed 's/^/    /' | tail -n 60
fi
zones
echo
} >> $OUT 2>&1
rm -f $BIN
