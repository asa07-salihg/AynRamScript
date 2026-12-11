#!/bin/bash
# usage: drop_benchmark.sh <total_MB> <files>     (as root, on a Linux test machine)
# Writes <files> files of random data, <total_MB> in all, into a folder of its own, reads them
# into the cache and times "echo 1 > /proc/sys/vm/drop_caches".
for a in "$1" "$2"; do
  case $a in ''|0|*[!0-9]*) echo "usage: $0 <total_MB> <files>"; exit 2 ;; esac
done
T=$1; F=$2; per=$((T/F)); [ $per -lt 1 ] && per=1
d=$(mktemp -d ./dropbench.XXXXXX) || exit 1      # not a fixed name: nothing of yours is removed
trap 'rm -rf "$d"' EXIT
for i in $(seq $F); do head -c ${per}M /dev/urandom > "$d/f$i"; done
sync; echo 1 > /proc/sys/vm/drop_caches
cat "$d"/* > /dev/null
c0=$(awk '/^Cached/{print $2}' /proc/meminfo)
s=$(date +%s%N); echo 1 > /proc/sys/vm/drop_caches; e=$(date +%s%N)
c1=$(awk '/^Cached/{print $2}' /proc/meminfo)
echo "total=${T}MB files=$F dropped=$(( (c0-c1)/1024 ))MB time=$(( (e-s)/1000000 ))ms"
