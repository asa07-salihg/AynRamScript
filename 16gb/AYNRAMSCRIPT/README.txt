AYNRAMSCRIPT

1. This folder has to be at   Download/AYNRAMSCRIPT   on the handheld's internal storage,
   with exactly that name.
2. Open Settings > Handheld Settings > Run script as Root
   (the menu is called Odin Settings or Thor Settings on some firmware, and it is
   under Advanced on Retroid).
3. Pick dropcache_run_plus.sh from this folder.
4. Open dropcache_status.txt in this folder. It should say "running".

After a reboot, run dropcache_run_plus.sh again, or run dropcache_autostart_on.sh once.

The other files you can pick:
  dropcache_run.sh            start without switching parked RAM on
  dropcache_stop.sh           stop
  dropcache_report.sh         write dropcache_report.txt (attach it when you report a problem)
  dropcache_apps.sh           write dropcache_apps.txt: the package names of your apps, for
                              watching an app other than DroidDeck (see dropcache.conf.example)
  dropcache_autostart_on.sh   start by itself after every reboot
  dropcache_autostart_off.sh  stop doing that
  dropcache_uninstall.sh      stop and remove everything outside this folder

Do not pick dropcache_body.sh, dropcache_ctl.sh or dropcache_tuning.sh: those are the
script itself and are used by the files above.

Full instructions: https://github.com/asa07-salihg/AynRamScript
