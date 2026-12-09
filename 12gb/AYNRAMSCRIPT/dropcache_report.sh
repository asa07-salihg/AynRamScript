# AYNRAMSCRIPT: write dropcache_report.txt (state, device, settings, full log) into this folder.
sh "$(find /sdcard/ -path '*/Android' -prune -o -name dropcache_ctl.sh -print0 2>/dev/null | xargs -0 ls -t | head -n 1)" report > /dev/null 2>&1 &
