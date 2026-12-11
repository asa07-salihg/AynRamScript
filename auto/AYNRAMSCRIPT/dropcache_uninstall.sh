# AYNRAMSCRIPT: stop and remove everything outside this folder. Then delete this folder yourself.
sh "$(find /sdcard/ -path '*/Android' -prune -o -name dropcache_ctl.sh -exec ls -t {} + 2>/dev/null | head -n 1)" uninstall > /dev/null 2>&1 &
