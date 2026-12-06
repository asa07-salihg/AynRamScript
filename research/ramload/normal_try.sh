# Experiment: bring ONE parked memory block online as Normal (usable by the GPU).
#   sh normal_try.sh try     online one parked block as Normal, write before/after
#   sh normal_try.sh check   read only: what happened to that block since
# A reboot puts every block back the way the firmware sets it up.
M=/sys/devices/system/memory
D=/sdcard/Download/AYNRAMSCRIPT
OUT=$D/normal_try.txt
PICKED=$D/normal_try_block.txt

zones() {
  awk '/^Node/ {z=$4} / present / && (z=="Normal" || z=="Movable") {p[z]=$2}
       / managed / && (z=="Normal" || z=="Movable") {m[z]=$2}
       /pages free/ && (z=="Normal" || z=="Movable") {f[z]=$3}
       END {for (z in p) printf "  %-8s present %d MB, managed %d MB, free %d MB\n", z, p[z]/256, m[z]/256, f[z]/256}' /proc/zoneinfo
}
blocks() {
  off=; for b in $M/memory*; do [ "$(cat $b/state)" = offline ] && off="$off ${b##*/memory}"; done
  echo "  offline blocks:${off:- none}"
}

{
echo "== $1 $(date '+%Y-%m-%d %H:%M:%S')"
case $1 in
  try)
    blocks; zones
    pick=
    for b in $M/memory*; do
      [ "$(cat $b/state)" = offline ] || continue
      case $(cat $b/valid_zones) in *Normal*) pick=${b##*/memory} ;; esac
    done
    if [ -z "$pick" ]; then
      echo "  no parked block that may go to Normal: nothing done (turn the screen off for a minute and try again)"
    else
      echo "  picked memory$pick, valid_zones: $(cat $M/memory$pick/valid_zones)"
      echo online_kernel > $M/memory$pick/state; rc=$?
      echo "  online_kernel exit code $rc, state now: $(cat $M/memory$pick/state), zone: $(cat $M/memory$pick/valid_zones)"
      echo $pick > $PICKED
      blocks; zones
    fi ;;
  check)
    pick=$(cat $PICKED 2>/dev/null)
    [ -n "$pick" ] && echo "  memory$pick: $(cat $M/memory$pick/state), zone: $(cat $M/memory$pick/valid_zones)"
    blocks; zones
    echo "  kernel messages about memory blocks (last 30):"
    dmesg 2>&1 | grep -i -e 'mem-offline' -e 'memory block' -e 'offlin' -e 'onlin' | tail -n 30 | sed 's/^/    /' ;;
esac
echo
} >> $OUT 2>&1
