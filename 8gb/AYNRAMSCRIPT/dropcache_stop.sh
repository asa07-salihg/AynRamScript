# AYNRAMSCRIPT: stop. The result is written to dropcache_status.txt in this folder.
sh "$(find /sdcard/ -path '*/Android' -prune -o -name dropcache_ctl.sh -print0 2>/dev/null | xargs -0 ls -t | head -n 1)" stop > /dev/null 2>&1 &
