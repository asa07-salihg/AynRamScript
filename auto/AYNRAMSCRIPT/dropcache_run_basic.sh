# AYNRAMSCRIPT: start basic (cache control only). Run it from Settings, Handheld Settings, Run script as Root.
sh "$(find /sdcard/ -path '*/Android' -prune -o -name dropcache_ctl.sh -print0 2>/dev/null | xargs -0 ls -t | head -n 1)" start > /dev/null 2>&1 &
