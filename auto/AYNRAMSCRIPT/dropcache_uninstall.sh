# AYNRAMSCRIPT: stop and remove everything outside this folder. Then delete this folder yourself.
sh "$(find /sdcard/Download/ /sdcard/ -maxdepth 3 -name dropcache_ctl.sh 2>/dev/null | head -n 1)" uninstall > /dev/null 2>&1 &
