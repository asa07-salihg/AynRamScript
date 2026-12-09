AYNRAMSCRIPT

1. Put this folder in Download, so that you have Download/AYNRAMSCRIPT. Anywhere
   else on the internal storage works too, except inside Android.
2. Open Settings > Handheld Settings > Run script as Root (called Odin Settings or
   Thor Settings on some firmware, and under Advanced on Retroid).
3. Pick dropcache_run_plus.sh in this folder. This is the Start (menu) file: a small
   window opens with the apps on your handheld.
4. Tick the apps you play with (DroidDeck is ticked already), switch Autostart on if
   it should start by itself after every reboot, and press Start. That's it, go and
   play.

To change the apps or autostart later, or to check that it is running: pick
dropcache_run_plus.sh again. The window shows what you picked last time. Press Start
to save a change, or Cancel to leave everything as it is. Either way,
dropcache_status.txt in this folder then says whether the script is running.

Without autostart, pick dropcache_run_plus.sh again after a reboot.

Which file does what:
  dropcache_run_plus.sh       Start (menu): also to change the apps or autostart, or
                              to check that it is running
  dropcache_run_basic.sh      Start (menu) without switching the parked RAM on
  dropcache_stop.sh           Stop
  dropcache_report.sh         Get a report to attach to an issue (dropcache_report.txt)
  dropcache_uninstall.sh      Remove it, then delete this folder

dropcache_body.sh, dropcache_ctl.sh, dropcache_tuning.sh and dropcache_picker.dex
are the script itself. Do not pick those.

Full instructions: https://github.com/asa07-salihg/AynRamScript
