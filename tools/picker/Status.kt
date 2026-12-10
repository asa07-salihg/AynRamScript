// The notification while the script runs, shown by the same program as the window:
//   CLASSPATH=dropcache_picker.dex app_process /system/bin Status post plus|basic|stopped
//   CLASSPATH=dropcache_picker.dex app_process /system/bin Status cancel
// Android does not show a notification that root posts, so it first switches to Android's
// own system user and starts itself again (a process keeps the user it had when it first
// talked to Android). The notification stays after this program has ended.
// It has no buttons. A tap or a swipe removes it, and the script reads in Android's event log
// which one it was: a tap opens the window, a swipe closes the script. "stopped" is the one
// left after Stop in the window: a tap there starts it again. It is kept on "Clear all".
// Lines it prints start with "# ".

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Looper
import android.os.Process
import kotlin.system.exitProcess

object Status {
    private const val CHANNEL = "aynramscript"
    private val OLD_CHANNELS = listOf("aynramscript_status", "aynramscript_test")   // from test builds
    private const val ID = 7008                 // NOTE_ID in dropcache_body.sh

    private fun note(text: String) {
        println("# $text")
        System.out.flush()
    }

    @JvmStatic
    fun main(args: Array<String>) {
        Thread.setDefaultUncaughtExceptionHandler { _, t ->
            note("failed: $t")
            t.stackTrace.take(8).forEach { note("  at $it") }
            exitProcess(1)
        }
        val what = args.getOrNull(0) ?: "post"
        val mode = args.getOrNull(1) ?: "plus"
        if (Process.myUid() == 0) {
            android.system.Os.setuid(1000)
            val again = ProcessBuilder("/system/bin/app_process", "/system/bin", "--nice-name=aynramscript_status",
                "Status", what, mode).inheritIO().start()
            exitProcess(again.waitFor())
        }
        Looper.prepareMainLooper()
        val thread = Class.forName("android.app.ActivityThread")
        val sys = thread.getMethod("getSystemContext").invoke(thread.getMethod("systemMain").invoke(null)) as Context
        val nm = sys.getSystemService(NotificationManager::class.java)
        if (what == "cancel") {
            nm.cancel(ID)
            note("removed")
            exitProcess(0)
        }
        // Low importance: no sound, listed under "Silent" with the other quiet notifications.
        val channel = NotificationChannel(CHANNEL, "AynRamScript", NotificationManager.IMPORTANCE_LOW)
        channel.setShowBadge(false)
        nm.createNotificationChannel(channel)
        for (old in OLD_CHANNELS) try { nm.deleteNotificationChannel(old) } catch (t: Throwable) { }
        // A broadcast nobody receives: it only makes the notification tappable.
        val tap = PendingIntent.getBroadcast(sys, 1, Intent("com.aynramscript.MENU"),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = Notification.Builder(sys, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(if (mode == "stopped") "AynRamScript is off" else "AynRamScript is on ($mode)")
            .setContentText(if (mode == "stopped") "Tap to start. Swipe to close completely." else "Tap for the menu. Swipe to close completely.")
            .setContentIntent(tap)
            .setAutoCancel(true)
            .setShowWhen(false)
            .build()
        n.flags = n.flags or Notification.FLAG_NO_CLEAR   // kept on "Clear all"; a swipe still removes it
        nm.notify(ID, n)
        note("posted")
        exitProcess(0)
    }
}
