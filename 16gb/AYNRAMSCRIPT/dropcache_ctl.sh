#!/system/bin/sh
# dropcache_ctl.sh - installs, starts, stops and reports. The files the user picks call this file.
#
#   start [plus]       show the window (apps to watch, autostart), then copy the script to
#                      /data/local/tmp and (re)start it
#   stop               stop it
#   report             write dropcache_report.txt into this folder
#   apps               write dropcache_apps.txt: package names of the apps on this device
#   autostart on|off   start it at every boot, or stop doing that
#   uninstall          stop it and remove everything outside this folder
#
# Every command writes its result to dropcache_status.txt in this folder, so it can be
# read on the device itself with any file manager.
#
# The script that does the actual work is dropcache_body.sh. This file never touches
# memory; it only copies files, starts and stops that script, and collects information.

MEDIA=/data/media/0               # the internal storage itself, faster to search as root
SDCARD=/sdcard                    # the same storage as apps see it
case $0 in */*) HERE=${0%/*} ;; *) HERE=. ;; esac     # the folder this file is in
case $HERE in "$MEDIA"/*) HERE=$SDCARD/${HERE#"$MEDIA"/} ;; esac   # written to as apps see it
DIR=/data/local/tmp               # the running copy lives here
BOOTF=/data/boot_start.sh         # AYN's firmware runs this file at boot, if it exists

BODY=$DIR/dropcache_body.sh
LOG=$DIR/dropcache_log.txt
STOP=$DIR/dropcache_stop
LOCKD=$DIR/dropcache.lock
CONF=$DIR/dropcache.conf
MODEF=$DIR/dropcache.mode         # remembers "plus" or "basic" from the last start
STATUS=$HERE/dropcache_status.txt
REPORT=$HERE/dropcache_report.txt
APPSF=$HERE/dropcache_apps.txt
PICKER=dropcache_picker.dex       # the app window, a small Kotlin program run with app_process
PICKER_WAIT=200                   # seconds after which a window that never answers is stopped
PKGDIR=/data/data                 # one folder per installed app, if 'pm' cannot be used

log() { echo "$(date '+%m-%d %T') $*" >> "$LOG"; }

# Rewrites the status file. $1 is the one line that says what just happened.
say() {
  {
    echo "AYNRAMSCRIPT"
    echo "$(date '+%Y-%m-%d %H:%M:%S')  $1"
    echo "autostart: $(autostart_state)"
    echo
    echo "This file is rewritten every time one of the files in this folder is run. After a"
    echo "reboot the script is not running, unless autostart is on."
    echo
    echo "Last lines of the log:"
    tail -n 25 "$LOG" 2>/dev/null
  } > "$STATUS" 2>/dev/null
  return 0
}

# Is the script running? -> $pid. The pid in the lock only counts if that process really
# is a copy of the script (not something else that got the same pid after a reboot).
running() {
  pid=
  [ -r "$LOCKD/pid" ] && read -r pid < "$LOCKD/pid"
  case $pid in ''|*[!0-9]*) pid=; return 1 ;; esac
  [ -r "/proc/$pid/cmdline" ] && grep -q dropcache_body "/proc/$pid/cmdline" 2>/dev/null
}

# Stops the running copy and waits until it is gone. Fine if nothing is running.
stop_running() {
  running || return 0
  old_pid=$pid
  : > "$STOP"                               # the script checks for this file
  kill -TERM "$old_pid" 2>/dev/null
  pkill -P "$old_pid" sleep 2>/dev/null     # end its current sleep so it reacts now
  waited=0
  while running && [ "$pid" = "$old_pid" ] && [ $waited -lt 40 ]; do
    sleep 1
    waited=$((waited + 1))
  done
  if running && [ "$pid" = "$old_pid" ]; then return 1; fi
  rm -f "$STOP"
  log "stopped (pid $old_pid)"
  return 0
}

# Copies the script and its tuning file to $DIR, and dropcache.conf if there is one.
install_files() {
  for file in dropcache_body.sh dropcache_tuning.sh; do
    [ -r "$HERE/$file" ] || return 1
    cp "$HERE/$file" "$DIR/$file.new" 2>/dev/null || return 1
    mv -f "$DIR/$file.new" "$DIR/$file" 2>/dev/null || return 1
    chmod 666 "$DIR/$file" 2>/dev/null      # so "adb push" can still replace it
  done
  if [ -r "$HERE/dropcache.conf" ]; then
    cp "$HERE/dropcache.conf" "$CONF" 2>/dev/null && chmod 666 "$CONF" 2>/dev/null
  else
    rm -f "$CONF"                           # no config in the folder = defaults
  fi
  return 0
}

saved_mode() {
  mode=plus
  [ -r "$MODEF" ] && read -r mode < "$MODEF"
  [ "$mode" = basic ] || mode=plus
}

# ---- autostart ----
# The boot file may be shared with other tools, so only our own line is ever added,
# replaced or removed.
autostart_state() {
  if grep -q dropcache_body "$BOOTF" 2>/dev/null; then echo on; else echo off; fi
}

remove_boot_line() {
  [ -f "$BOOTF" ] || return 0
  grep -v dropcache_body "$BOOTF" > "$DIR/dropcache_boot.tmp" 2>/dev/null
  if [ $? -gt 1 ]; then                     # grep could not read the file
    rm -f "$DIR/dropcache_boot.tmp"
    return 1
  fi
  if [ -s "$DIR/dropcache_boot.tmp" ]; then
    cat "$DIR/dropcache_boot.tmp" > "$BOOTF"
  else
    rm -f "$BOOTF"                          # ours was the only line
  fi
  rm -f "$DIR/dropcache_boot.tmp"
  return 0
}

add_boot_line() {
  saved_mode
  remove_boot_line || return 1
  if [ "$mode" = plus ]; then
    echo "sh $BODY plus > /dev/null 2>&1 &" >> "$BOOTF" 2>/dev/null
  else
    echo "sh $BODY > /dev/null 2>&1 &" >> "$BOOTF" 2>/dev/null
  fi
}

# ---- the commands ----
cmd_start() {
  if [ "$1" = plus ]; then mode=plus; else mode=basic; fi
  if [ -z "$AYNRAM_NEWEST" ] && newest_copy; then
    say "started the newer copy in $newest_dir (version $newest_version)"
    AYNRAM_NEWEST=1 exec sh "$newest_dir/dropcache_ctl.sh" start "$@"
  fi
  show_window
  window=$?
  if [ $window = 1 ]; then
    if [ -n "$why_not" ]; then
      say "$why_not"
    elif running; then
      last_mode=; [ -r "$MODEF" ] && read -r last_mode < "$MODEF"
      say "window closed, nothing changed. Still running (pid $pid), ${last_mode:-plus}. Watching $(echo "$watched" | tr ',' ' '), autostart $(autostart_state)"
    else
      say "window closed, nothing changed. Not running: press Start to start it."
    fi
    return 0
  fi
  [ $window = 2 ] && list_apps_file quiet
  if ! stop_running; then
    say "start failed: the running copy (pid $old_pid) did not stop. Reboot and try again."
    return 1
  fi
  if ! install_files; then
    say "start failed: could not copy the script from $HERE to $DIR"
    return 1
  fi
  echo "$mode" > "$MODEF"; chmod 666 "$MODEF" 2>/dev/null
  case $(conf_value AUTOSTART) in                     # boot follows dropcache.conf and the last start
    on) add_boot_line ;;
    off) remove_boot_line ;;
    *) [ "$(autostart_state)" = on ] && add_boot_line ;;
  esac

  if [ "$mode" = plus ]; then
    sh "$BODY" plus > /dev/null 2>&1 &
  else
    sh "$BODY" > /dev/null 2>&1 &
  fi
  waited=0
  until running || [ $waited -ge 10 ]; do
    sleep 1
    waited=$((waited + 1))
  done
  if running; then
    if [ $window = 0 ]; then
      watched_apps
      say "running (pid $pid), $mode. Watching $(echo "$watched" | tr ',' ' '), autostart $(autostart_state)"
    else
      say "running (pid $pid), $mode"
    fi
  else
    say "start failed: the script did not come up. The log lines below may say why."
    return 1
  fi
}

cmd_stop() {
  if ! running; then
    say "not running"
  elif stop_running; then
    say "stopped"
  else
    say "stop failed: pid $old_pid is still there. A reboot stops it for sure."
    return 1
  fi
}

cmd_report() {
  apps=com.droiddeck.launcher
  if [ -r "$CONF" ]; then
    listed=$(sed -n 's/^ *APPS *= *//p' "$CONF" | tr -d '\r' | tr ',' ' ' | tr -cd 'A-Za-z0-9._ ')
    [ -n "$listed" ] && apps=$listed
  fi
  {
    echo "AYNRAMSCRIPT report, $(date '+%Y-%m-%d %H:%M:%S')"
    echo
    echo "== state"
    if running; then echo "running (pid $pid)"; else echo "not running"; fi
    saved_mode
    echo "last start: $mode"
    echo "autostart: $(autostart_state)"
    echo "installed: $(grep -m1 '^VERSION=' "$BODY" 2>/dev/null) $(grep -m1 '^TUNING=' "$DIR/dropcache_tuning.sh" 2>/dev/null)"
    echo
    echo "== device"
    for prop in ro.product.manufacturer ro.product.model ro.product.device ro.build.display.id ro.build.version.release ro.soc.model; do
      echo "$prop=$(getprop $prop 2>/dev/null)"
    done
    echo
    echo "== memory"
    grep -e '^MemTotal' -e '^MemFree' -e '^MemAvailable' -e '^Cached' -e '(file)' -e '^Swap' /proc/meminfo 2>&1
    cat /proc/pressure/memory 2>&1
    echo "memory blocks: $(ls -d /sys/devices/system/memory/memory* 2>/dev/null | wc -l), offline: $(grep -l offline /sys/devices/system/memory/memory*/state 2>/dev/null | wc -l)"
    echo
    echo "== zones and watermarks (what lmkd compares free memory with)"
    grep -e '^Node' -e 'pages free' -e ' min ' -e ' low ' -e ' high ' -e ' present' -e ' managed' -e 'protection' -e 'nr_free_cma' /proc/zoneinfo 2>&1
    echo "watermark_scale_factor=$(cat /proc/sys/vm/watermark_scale_factor 2>&1) min_free_kbytes=$(cat /proc/sys/vm/min_free_kbytes 2>&1)"
    echo "-- vendor lmkd settings"
    grep -o 'Name="ro\.lmk\.[a-z_]*" *Value="[^"]*"' /vendor/etc/perf/perfconfigstore.xml 2>&1
    echo
    echo "== graphics memory (what can keep the RAM from going back)"
    echo "freed graphics memory kept in the pools: $(cat /sys/kernel/dma_heap/total_pools_kb 2>/dev/null || echo unknown) kB"
    if command -v timeout > /dev/null 2>&1; then
      timeout 20 dumpsys meminfo 2>/dev/null | grep -e 'DMA-BUF' -e 'GPU:' -e 'Lost RAM' -e 'ZRAM'
    else
      dumpsys meminfo 2>/dev/null | grep -e 'DMA-BUF' -e 'GPU:' -e 'Lost RAM' -e 'ZRAM'
    fi
    echo
    echo "== developer options and what Android may close"
    for key in development_settings_enabled settings_enable_monitor_phantom_procs always_finish_activities; do
      echo "$key=$(settings get global $key 2>/dev/null)"
    done
    echo "max_phantom_processes=$(device_config get activity_manager max_phantom_processes 2>/dev/null)"
    echo
    echo "== dropcache.conf"
    if [ -r "$CONF" ]; then cat "$CONF"; else echo "(none, defaults in use)"; fi
    echo
    echo "== why Android last closed the watched apps"
    for app in $apps; do
      echo "-- $app"
      if command -v timeout > /dev/null 2>&1; then
        timeout 10 dumpsys activity exit-info "$app" 2>&1 | head -n 60
      else
        dumpsys activity exit-info "$app" 2>&1 | head -n 60
      fi
    done
    echo
    echo "== recent kills (who closed what, newest last)"
    logcat -d -b events 2>/dev/null | grep -e 'am_kill' | tail -n 30
    logcat -d 2>/dev/null | grep -i -e 'lowmemorykiller' -e 'lmkd' -e 'phantom' | grep -v 'avc:' | tail -n 30
    echo
    echo "== log"
    cat "$LOG" 2>&1
  } > "$REPORT" 2>&1
  say "report written to $REPORT"
}

# Version of the copy in folder $1 as a number that sorts: 8.6 -> 8006000, 8.5.1 -> 8005001.
version_key() {
  sed -n 's/^VERSION=//p' "$1/dropcache_body.sh" 2>/dev/null | head -n 1 |
    awk -F. '$1 ~ /^[0-9]+$/ { printf "%d\n", $1 * 1000000 + $2 * 1000 + $3 }'
}

# Is there a newer copy of this folder on the internal storage? The whole storage is searched
# except Android/, as root through $MEDIA when that can be read, else through $SDCARD.
# -> $newest_dir and $newest_version (0 = yes, 1 = this copy is the newest or the only one)
newest_copy() {
  own=$(version_key "$HERE"); [ -n "$own" ] || own=0
  if ls "$MEDIA" > /dev/null 2>&1; then root=$MEDIA; else root=$SDCARD; fi
  best=$(find "$root" -path "$root/Android" -prune -o -name dropcache_ctl.sh -print 2>/dev/null |
    while IFS= read -r found; do
      dir=${found%/*}
      case $dir in "$MEDIA"/*) dir=$SDCARD/${dir#"$MEDIA"/} ;; esac
      key=$(version_key "$dir")
      [ -n "$key" ] && [ "$key" -gt "$own" ] && echo "$key $dir"
    done | sort -n | tail -n 1)
  [ -n "$best" ] || return 1
  newest_dir=${best#* }
  newest_version=$(sed -n 's/^VERSION=//p' "$newest_dir/dropcache_body.sh" | head -n 1)
  return 0
}

# The value of $1 in the dropcache.conf of this folder (the last line wins), or nothing.
conf_value() {
  sed -n "s/^ *$1 *= *//p" "$HERE/dropcache.conf" 2>/dev/null | tail -n 1 | tr -d '\r' | sed 's/#.*//; s/ *$//'
}

# The apps that file lists, or the default. -> $watched (commas)
watched_apps() {
  watched=$(conf_value APPS | tr ' ' ',' | tr -s ',' | sed 's/^,//; s/,$//')
  case $watched in ''|*[!A-Za-z0-9._,]*) watched=com.droiddeck.launcher ;; esac
}

# Sets $1=$2 in the dropcache.conf of this folder. Without that file, it starts from
# dropcache.conf.example. The line takes the place of the "#$1=" example line if there is
# one; every other line stays as it is. An empty $2 takes the line out (the default applies).
set_conf() {
  conf=$HERE/dropcache.conf
  if [ ! -f "$conf" ]; then
    if [ -r "$HERE/dropcache.conf.example" ]; then
      cp "$HERE/dropcache.conf.example" "$conf" 2>/dev/null || return 1
    else
      : > "$conf" 2>/dev/null || return 1
    fi
  fi
  awk -v key="$1" -v value="$2" '
    $0 ~ "^[ \t]*" key "[ \t]*=" { next }
    !done && $0 ~ "^[ \t]*#[ \t]*" key "[ \t]*=" { if (value != "") print key "=" value; else print; done = 1; next }
    { print }
    END { if (!done && value != "") print key "=" value }
  ' "$conf" > "$conf.new" 2>/dev/null && mv -f "$conf.new" "$conf" 2>/dev/null
}

# The window: the apps on the handheld with the watched ones ticked, and the autostart
# switch. Start writes both into dropcache.conf. -> 0 after Start, 1 after Cancel (or when
# it can't go on; $why_not says why), 2 when the window can't be shown on this device.
# Then the window's own notes go into the log, so a report shows why.
show_window() {
  why_not=
  if pidof aynramscript_picker > /dev/null 2>&1; then
    why_not="the window is already open"
    return 1
  fi
  [ -r "$HERE/$PICKER" ] && cp "$HERE/$PICKER" "$DIR/$PICKER" 2>/dev/null || return 2
  chmod 644 "$DIR/$PICKER" 2>/dev/null
  watched_apps
  auto=$(conf_value AUTOSTART)
  case $auto in on|off) ;; *) auto=$(autostart_state) ;; esac
  limit=
  command -v timeout > /dev/null 2>&1 && limit="timeout $PICKER_WAIT"
  output=$(CLASSPATH="$DIR/$PICKER" $limit app_process /system/bin --nice-name=aynramscript_picker Picker \
           "$watched" "$auto" 2>/dev/null | tr -d '\r')
  answer=$(printf '%s\n' "$output" | grep -v '^# ' | tail -n 1)
  case $answer in
    CANCEL) return 1 ;;
    APPS|"APPS "*) ;;
    *)
      log "no window (${answer:-no answer}), starting without it. What the window said:"
      printf '%s\n' "$output" | sed -n 's/^# /  /p' | head -n 40 | while IFS= read -r line; do log "$line"; done
      return 2 ;;
  esac
  output=$(printf '%s\n' "$output" | grep -v '^# ')
  picked=${answer#APPS}; picked=${picked# }
  picked_auto=$(printf '%s\n' "$output" | sed -n 's/^AUTOSTART //p' | tail -n 1)
  case $picked in
    *[!A-Za-z0-9._,]*) why_not="start failed: the window gave back something that is not a package name"; return 1 ;;
  esac
  if ! set_conf APPS "$picked"; then
    why_not="start failed: could not write $HERE/dropcache.conf"
    return 1
  fi
  case $picked_auto in on|off) set_conf AUTOSTART "$picked_auto" ;; esac
  return 0
}

# Writes dropcache_apps.txt: the package names of the installed apps. For handhelds where
# the window can't be shown. $1 = quiet: no status line when it worked.
list_apps_file() {
  installed=$(pm list packages -3 2>/dev/null | sed -n 's/^package://p' | tr -d '\r' | sort)
  title="The apps you installed, by package name:"
  if [ -z "$installed" ]; then              # 'pm' did not answer: use the app data folders
    installed=$(ls "$PKGDIR" 2>/dev/null | sort)
    title="All apps on this device, by package name:"
  fi
  if [ -z "$installed" ]; then
    [ "$1" = quiet ] || say "apps failed: could not read the list of installed apps"
    return 1
  fi
  {
    echo "AYNRAMSCRIPT apps, $(date '+%Y-%m-%d %H:%M:%S')"
    echo
    echo "The window for picking apps can't be shown on this device. To have the script watch"
    echo "apps other than DroidDeck: copy dropcache.conf.example to dropcache.conf, write"
    echo "their package names from the list below into the APPS line, separated by commas,"
    echo "then start again with dropcache_run_plus.sh. For example:"
    echo
    echo "APPS=com.droiddeck.launcher,another.package.name"
    echo
    echo "The script only acts while one of them is open. Only DroidDeck has been tested."
    echo
    echo "$title"
    printf '%s\n' "$installed" | sed 's/^/  /'
  } > "$APPSF" 2>&1
  [ "$1" = quiet ] || say "app list written to $APPSF"
}

cmd_apps() {
  list_apps_file
}

cmd_autostart() {
  case $1 in
    on)
      if ! install_files; then
        say "autostart failed: could not copy the script from $HERE to $DIR"
        return 1
      fi
      if add_boot_line; then
        say "autostart switched on ($mode). It follows the way you last started the script."
      else
        say "autostart failed: cannot write $BOOTF on this firmware"
        return 1
      fi ;;
    off)
      if remove_boot_line; then
        say "autostart switched off"
      else
        say "autostart: cannot read $BOOTF, nothing changed"
        return 1
      fi ;;
    *)
      echo "usage: dropcache_ctl.sh autostart on|off" ;;
  esac
}

cmd_uninstall() {
  stop_running
  remove_boot_line
  rm -rf "$LOCKD"
  rm -f "$BODY" "$BODY.new" "$DIR/dropcache_tuning.sh" "$DIR/dropcache_tuning.sh.new" \
        "$CONF" "$MODEF" "$LOG" "$LOG.tmp" "$STOP" "$DIR/$PICKER"
  say "uninstalled. Nothing of it is left on the system; this folder can be deleted."
}

case $1 in
  start)     cmd_start "$2" ;;
  stop)      cmd_stop ;;
  report)    cmd_report ;;
  apps)      cmd_apps ;;
  autostart) cmd_autostart "$2" ;;
  uninstall) cmd_uninstall ;;
  *) echo "usage: dropcache_ctl.sh start [plus] | stop | report | apps | autostart on|off | uninstall" ;;
esac
