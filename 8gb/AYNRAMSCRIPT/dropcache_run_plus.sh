# AYNRAMSCRIPT: start plus (cache control and parked RAM switched on). Recommended.
sh "$(find /sdcard/Download/ /sdcard/ -maxdepth 3 -name dropcache_ctl.sh 2>/dev/null | head -n 1)" start plus > /dev/null 2>&1 &
