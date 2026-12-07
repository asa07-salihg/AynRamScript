# Experiment: put the RAM that plus moved to the Normal zone back in the Movable zone,
# without a reboot. Every Normal block above the lowest Movable block is switched off (the
# kernel moves its data away) and switched back on as Movable. A block whose data can't be
# moved is refused and stays in Normal. A switch-off gets at most LIMIT seconds; after that
# it is stopped and the block stays as it was. Only 128 MB is ever off at a time.
#   sh revert_try.sh try
#   sh revert_try.sh clean      first frees what the kernel can let go of (file cache, slab,
#                               the dma-buf and GPU page pools through their shrinkers) and
#                               compacts memory, then tries twice
#   sh revert_try.sh check      read only: zones, blocks, kernel messages
M=/sys/devices/system/memory
D=/sdcard/Download/AYNRAMSCRIPT
OUT=$D/revert_try.txt
LIMIT=5
TO=
command -v timeout > /dev/null 2>&1 && TO=timeout

up() { read -r u rest < /proc/uptime; echo $u; }
since() { awk -v a="$1" -v b="$(up)" 'BEGIN { printf "%.2f", b - a }'; }
zones() {
  awk '/^Node/ {z=$4} / present / && (z=="Normal" || z=="Movable") {p[z]=$2}
       /pages free/ && (z=="Normal" || z=="Movable") {f[z]=$3}
       END {for (z in p) printf "  %-8s present %d MB, free %d MB\n", z, p[z]/256, f[z]/256}' /proc/zoneinfo
}
numbers() { ls $M | sed -n 's/^memory\([0-9][0-9]*\)$/\1/p' | sort -n; }

# The RAM the mem-offline driver handles starts at the lowest block that is in the
# Movable zone or switched off. Everything below it is the kernel's own RAM and is not
# touched.
first_hot() {
  for n in $(numbers); do
    s=$(cat $M/memory$n/state); z=$(cat $M/memory$n/valid_zones)
    if [ "$s" = offline ] || [ "$z" = Movable ]; then echo $n; return; fi
  done
}
blocks() {
  low=$(first_hot)
  if [ -z "$low" ]; then echo "  no block in the Movable zone or switched off"; return; fi
  echo "  RAM handled by the driver starts at memory$low"
  for n in $(numbers); do
    [ $n -ge $low ] && echo "  memory$n $(cat $M/memory$n/state) $(cat $M/memory$n/valid_zones)"
  done
}

# What the kernel holds and where: pageblocks by type in each zone, slab, page tables,
# the dma-buf page pools.
stats() {
  awk '/^Number of blocks type/ {h=1; print "  " $0; next} h && / zone +(Normal|Movable)/ {print "  " $0} h && /^$/ {h=0}' /proc/pagetypeinfo 2>&1
  grep -e '^Slab' -e '^SReclaimable' -e '^SUnreclaim' -e '^KernelStack' -e '^PageTables' /proc/meminfo | sed 's/^/  /'
  [ -r /sys/kernel/dma_heap/total_pools_kb ] && echo "  dma-buf pools: $(cat /sys/kernel/dma_heap/total_pools_kb) kB"
}

# Hands back what can be handed back: 3 = file cache plus slab, which also runs every
# shrinker (the dma-buf and GPU page pools have one). Then compacts memory.
cleanup() {
  sync
  echo 3 > /proc/sys/vm/drop_caches
  echo 1 > /proc/sys/vm/compact_memory
  sleep 1
}

switch_off() {
  if [ -n "$TO" ]; then
    msg=$($TO $LIMIT sh -c "echo offline > $1/state" 2>&1)
  else
    msg=$( { echo offline > $1/state; } 2>&1 )
  fi
}

attempt() {
    low=$(first_hot)
    start=$(up); back=0; refused=0; failed=0
    if [ -n "$low" ]; then
      for n in $(numbers); do
        [ $n -gt $low ] || continue
        f=$M/memory$n
        [ "$(cat $f/state)" = online ] && [ "$(cat $f/valid_zones)" = Normal ] || continue
        t=$(up)
        switch_off $f
        if [ "$(cat $f/state)" != offline ]; then
          refused=$((refused + 1))
          echo "  memory$n: switching off refused after $(since $t) s ($msg), stays: $(cat $f/state) $(cat $f/valid_zones)"
          continue
        fi
        off=$(since $t); offzones=$(cat $f/valid_zones)
        msg=$( { echo online_movable > $f/state; } 2>&1 )
        if [ "$(cat $f/state)" = online ] && [ "$(cat $f/valid_zones)" = Movable ]; then
          back=$((back + 1))
          echo "  memory$n: off in $off s (could be: $offzones), on as Movable in $(since $t) s total"
        else
          failed=$((failed + 1))
          echo "  memory$n: off in $off s (could be: $offzones), online_movable FAILED ($msg); back to Normal"
          { echo online_kernel > $f/state; } 2>/dev/null
          echo "  memory$n now: $(cat $f/state) $(cat $f/valid_zones)"
        fi
      done
    fi
    echo "  back in Movable: $back, refused: $refused, Movable not allowed: $failed, $(since $start) s in all"
}

{
echo "== $1 $(date '+%Y-%m-%d %H:%M:%S')"
echo "  timeout command: ${TO:-none, a switch-off is not limited}"
case $1 in
  try)
    zones; blocks
    attempt
    zones; blocks ;;
  clean)
    zones; stats; blocks
    t0=$(up); cleanup
    echo "  freed and compacted in $(since $t0) s"
    zones; stats
    echo "  -- first pass"
    attempt
    echo "  -- second pass, after freeing again"
    cleanup; attempt
    zones; stats; blocks ;;
  check)
    zones; blocks
    echo "  kernel messages about memory blocks (last 30):"
    dmesg 2>&1 | grep -i -e 'mem-offline' -e 'memory block' -e 'offlin' -e 'onlin' -e 'migrat' | tail -n 30 | sed 's/^/    /' ;;
esac
echo
} >> $OUT 2>&1
