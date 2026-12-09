# AYNRAMSCRIPT: write dropcache_report.txt (state, device, settings, full log) into this folder.
sh "$(find /sdcard/Download/ /sdcard/ -maxdepth 3 -name dropcache_ctl.sh 2>/dev/null | head -n 1)" report > /dev/null 2>&1 &
