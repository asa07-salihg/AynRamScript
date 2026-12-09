# AYNRAMSCRIPT: start basic (cache control only). Run it from Settings, Handheld Settings, Run script as Root.
sh "$(find /sdcard/Download/ /sdcard/ -maxdepth 3 -name dropcache_ctl.sh 2>/dev/null | head -n 1)" start > /dev/null 2>&1 &
