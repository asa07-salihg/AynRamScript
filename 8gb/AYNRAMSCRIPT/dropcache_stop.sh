# AYNRAMSCRIPT: stop. The result is written to dropcache_status.txt in this folder.
sh "$(find /sdcard/Download/ /sdcard/ -maxdepth 3 -name dropcache_ctl.sh 2>/dev/null | head -n 1)" stop > /dev/null 2>&1 &
