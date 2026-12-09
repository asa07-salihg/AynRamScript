# AYNRAMSCRIPT: start plus (cache control and parked RAM switched on). Recommended.
sh "$(find /sdcard/ -path '*/Android' -prune -o -name dropcache_ctl.sh -print0 2>/dev/null | xargs -0 ls -t | head -n 1)" start plus > /dev/null 2>&1 &
