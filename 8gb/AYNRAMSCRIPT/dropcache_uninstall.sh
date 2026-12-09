# AYNRAMSCRIPT: stop and remove everything outside this folder. Then delete this folder yourself.
sh "$(find /sdcard/ -path '*/Android' -prune -o -name dropcache_ctl.sh -print0 2>/dev/null | xargs -0 ls -t | head -n 1)" uninstall > /dev/null 2>&1 &
