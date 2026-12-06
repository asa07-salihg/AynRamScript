# Experiment: move one 1 GB segment that is ON in the Movable zone over to Normal, block by
# block (switch a block off, which makes the kernel move its data away, then back on as
# Normal). Only 128 MB is ever off at a time. A reboot puts everything back.
#   sh convert_try.sh try [first block]   default 376, the segment 376-383
#   sh convert_try.sh check               read only: zones, blocks, kernel messages
M=/sys/devices/system/memory
D=/sdcard/Download/AYNRAMSCRIPT
OUT=$D/convert_try.txt
first=${2:-376}

up() { read -r u rest < /proc/uptime; echo $u; }
since() { awk -v a="$1" -v b="$(up)" 'BEGIN { printf "%.2f", b - a }'; }
zones() {
  awk '/^Node/ {z=$4} / present / && (z=="Normal" || z=="Movable") {p[z]=$2}
       /pages free/ && (z=="Normal" || z=="Movable") {f[z]=$3}
       END {for (z in p) printf "  %-8s present %d MB, free %d MB\n", z, p[z]/256, f[z]/256}' /proc/zoneinfo
}
segment() {
  b=$first
  while [ $b -lt $((first + 8)) ]; do
    echo "  memory$b $(cat $M/memory$b/state) $(cat $M/memory$b/valid_zones)"
    b=$((b + 1))
  done
}

{
echo "== $1 $(date '+%Y-%m-%d %H:%M:%S')"
case $1 in
  try)
    zones; segment
    start=$(up); moved=0; refused=0
    b=$first
    while [ $b -lt $((first + 8)) ]; do
      f=$M/memory$b
      if [ "$(cat $f/state)" != online ] || [ "$(cat $f/valid_zones)" != Movable ]; then
        echo "  memory$b skipped: $(cat $f/state) $(cat $f/valid_zones)"
      else
        t=$(up)
        msg=$( { echo offline > $f/state; } 2>&1 ); rc=$?
        if [ $rc -ne 0 ]; then
          refused=$((refused + 1))
          echo "  memory$b: switching off refused after $(since $t) s ($msg), left as it was: $(cat $f/state)"
        else
          off=$(since $t)
          msg=$( { echo online_kernel > $f/state; } 2>&1 ); rc=$?
          if [ $rc -eq 0 ]; then
            moved=$((moved + 1))
            echo "  memory$b: off in $off s, on as $(cat $f/valid_zones) in $(since $t) s total"
          else
            echo "  memory$b: off in $off s, online_kernel FAILED ($msg); trying Movable again"
            echo online_movable > $f/state 2>&1
            echo "  memory$b now: $(cat $f/state) $(cat $f/valid_zones)"
          fi
        fi
      fi
      b=$((b + 1))
    done
    echo "  moved $moved blocks to Normal, $refused refused, $(since $start) s in all"
    zones; segment ;;
  check)
    zones; segment
    echo "  kernel messages about memory blocks (last 30):"
    dmesg 2>&1 | grep -i -e 'mem-offline' -e 'memory block' -e 'offlin' -e 'onlin' -e 'migrat' | tail -n 30 | sed 's/^/    /' ;;
esac
echo
} >> $OUT 2>&1
