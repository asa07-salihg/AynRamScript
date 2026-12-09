AYNRAMSCRIPT

1. Put this folder at   Download/AYNRAMSCRIPT   on the handheld's internal storage. One
   folder deeper or at the top of the storage works too. Keep only one copy of it.
2. Open Settings > Handheld Settings > Run script as Root
   (the menu is called Odin Settings or Thor Settings on some firmware, and it is
   under Advanced on Retroid).
3. Pick dropcache_run_plus.sh from this folder. A window opens: tick the apps you play
   with, switch Autostart on if you want it to start by itself after every reboot, and
   press Start.
4. Open dropcache_status.txt in this folder. It should say "running".

Without autostart, run dropcache_run_plus.sh again after a reboot.

The other files you can pick:
  dropcache_run_basic.sh      start without switching parked RAM on
  dropcache_stop.sh           stop
  dropcache_report.sh         write dropcache_report.txt (attach it when you report a problem)
  dropcache_uninstall.sh      stop and remove everything outside this folder

Do not pick dropcache_body.sh, dropcache_ctl.sh, dropcache_tuning.sh or
dropcache_picker.dex: those are the script itself and are used by the files above.

Full instructions: https://github.com/asa07-salihg/AynRamScript
