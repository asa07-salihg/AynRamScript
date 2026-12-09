// The window that opens when the script is started: the apps on the handheld with a tick
// box each, and an autostart switch.
// dropcache_ctl.sh runs it as root with app_process, so nothing is installed and no
// permission is asked for:
//   CLASSPATH=dropcache_picker.dex app_process /system/bin Picker pkg,pkg,... on|off
// The packages given are ticked at the start, and the autostart switch is set to the second
// argument. It answers and exits:
//   AUTOSTART on|off, then APPS pkg,pkg,...   after Start
//   CANCEL                                    after Cancel, Back, or 3 minutes without an answer
//   ERROR                                     when no window could be shown, or the program failed
// Lines starting with "# " say what happened along the way.
//
// A process started this way is not an app, and a few things Android does for apps have to
// be done here by hand: loading the system fonts, getting at the settings provider, and
// finding a window type that gets key and keyboard focus. Build it with tools/build_picker.sh.

import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.StateListDrawable
import android.os.Binder
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.text.Editable
import android.text.TextWatcher
import android.view.ContextThemeWrapper
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import kotlin.system.exitProcess

object Picker {
    class App(val label: String, val pkg: String, val icon: Drawable?)

    private lateinit var wm: WindowManager
    private var root: View? = null
    private var done = false
    @Volatile private var windowUp = false

    private fun note(text: String) {
        println("# $text")
        System.out.flush()
    }

    private fun trace(what: String, t: Throwable) {
        note("$what: $t")
        t.stackTrace.take(20).forEach { note("  at $it") }
    }

    @Synchronized
    private fun finish(line: String) {
        if (done) return
        done = true
        try {
            root?.let { wm.removeViewImmediate(it) }
        } catch (t: Throwable) {
            note("remove: $t")
        }
        println(line)
        System.out.flush()
        exitProcess(0)
    }

    // Widgets read system settings through the settings provider. A process that is not an app
    // is refused it, so the provider is asked for the way the "content" shell command does it,
    // and handed to the settings classes.
    private fun fixSettings() {
        val provider = try {
            val am = Class.forName("android.app.ActivityManager").getMethod("getService").invoke(null)
            val get = am.javaClass.getMethod("getContentProviderExternal",
                String::class.java, Int::class.javaPrimitiveType, IBinder::class.java, String::class.java)
            val holder = get.invoke(am, "settings", 0, Binder(), "aynramscript")
            holder.javaClass.getField("provider").get(holder)
        } catch (t: Throwable) {
            trace("settings provider", t)
            return
        }
        note("settings provider ${provider != null}")
        for (name in listOf("System", "Secure", "Global", "Config")) {
            try {
                val field = Class.forName("android.provider.Settings$$name").getDeclaredField("sProviderHolder")
                field.isAccessible = true
                val holder = field.get(null)
                val inner = holder.javaClass.getDeclaredField("mContentProvider")
                inner.isAccessible = true
                inner.set(holder, provider)
            } catch (t: Throwable) {
                note("settings holder $name: $t")
            }
        }
    }

    @JvmStatic
    fun main(args: Array<String>) {
        Thread.setDefaultUncaughtExceptionHandler { _, t ->
            trace("crash", t)
            println("ERROR")
            System.out.flush()
            exitProcess(1)
        }
        // Started first, so that a step that hangs before the window is up is stopped too.
        Thread {
            Thread.sleep(180_000)
            note(if (windowUp) "no answer in 3 minutes" else "the window did not come up in 3 minutes")
            finish(if (windowUp) "CANCEL" else "ERROR")
        }.apply { isDaemon = true }.start()
        val ticked = LinkedHashSet<String>()
        args.getOrNull(0)?.split(",")?.map { it.trim() }?.filter { it.isNotEmpty() }?.let { ticked.addAll(it) }
        val autostartAtStart = args.getOrNull(1) == "on"

        Looper.prepareMainLooper()
        // app_process skips what zygote does for apps: loading the system fonts
        try {
            Typeface::class.java.getMethod("loadPreinstalledSystemFontMap").invoke(null)
            note("fonts loaded")
        } catch (t: Throwable) {
            trace("fonts", t)
        }
        val activityThread = Class.forName("android.app.ActivityThread")
        val thread = activityThread.getMethod("systemMain").invoke(null)
        val sys = activityThread.getMethod("getSystemContext").invoke(thread) as Context
        fixSettings()
        val ctx = ContextThemeWrapper(sys, android.R.style.Theme_DeviceDefault_Light_Dialog)
        note("context ${sys.packageName}")

        val pm = sys.packageManager
        val launch = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val all = pm.queryIntentActivities(launch, 0)
            .distinctBy { it.activityInfo.packageName }
            .map { ri ->
                val icon = try { ri.loadIcon(pm) } catch (t: Throwable) { null }
                App(ri.loadLabel(pm).toString(), ri.activityInfo.packageName, icon)
            }
            .sortedWith(compareBy<App> { it.pkg !in ticked }.thenBy { it.label.lowercase() })
        note("${all.size} apps")

        note("building the window")
        val metrics = sys.resources.displayMetrics
        val dp = metrics.density
        fun px(v: Int) = (v * dp).toInt()

        val dim = object : FrameLayout(ctx) {
            override fun dispatchKeyEvent(e: KeyEvent): Boolean {
                if (e.keyCode == KeyEvent.KEYCODE_BACK) {
                    if (e.action == KeyEvent.ACTION_UP) finish("CANCEL")
                    return true
                }
                return super.dispatchKeyEvent(e)
            }
        }
        dim.setBackgroundColor(0x99000000.toInt())

        val box = LinearLayout(ctx)
        box.orientation = LinearLayout.VERTICAL
        box.setPadding(px(12), px(12), px(12), px(12))
        box.background = GradientDrawable().apply {
            setColor(Color.WHITE)
            cornerRadius = 12 * dp
        }
        val width = minOf((metrics.widthPixels * 0.7f).toInt(), px(560))
        val height = (metrics.heightPixels * 0.85f).toInt()
        dim.addView(box, FrameLayout.LayoutParams(width, height, Gravity.CENTER))

        // search bar, and the autostart switch to its right
        var search: EditText? = null
        var autostart: Switch? = null
        try {
            val field = EditText(ctx)
            field.hint = "Search"
            field.isSingleLine = true
            val switch = Switch(ctx)
            switch.text = "Autostart"
            switch.setTextColor(0xFF202020.toInt())
            switch.isChecked = autostartAtStart
            val top = LinearLayout(ctx)
            top.orientation = LinearLayout.HORIZONTAL
            top.gravity = Gravity.CENTER_VERTICAL
            top.addView(field, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            top.addView(switch, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT).apply {
                setMargins(px(12), 0, px(4), 0)
            })
            box.addView(top, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            search = field
            autostart = switch
            note("search bar ok")
        } catch (t: Throwable) {
            trace("no search bar", t)
        }

        // a plain scroll view: ListView reads system settings, which a process that is not an app may not
        val shown = ArrayList(all)
        val scroll = ScrollView(ctx)
        val rows = LinearLayout(ctx)
        rows.orientation = LinearLayout.VERTICAL
        scroll.addView(rows, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        box.addView(scroll, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))

        fun fill() {
            rows.removeAllViews()
            for (app in shown) {
                val row = LinearLayout(ctx)
                row.orientation = LinearLayout.HORIZONTAL
                row.gravity = Gravity.CENTER_VERTICAL
                row.setPadding(px(8), px(8), px(8), px(8))
                row.isFocusable = true
                row.isClickable = true
                row.background = StateListDrawable().apply {
                    addState(intArrayOf(android.R.attr.state_focused), ColorDrawable(0x22000000))
                    addState(intArrayOf(android.R.attr.state_pressed), ColorDrawable(0x22000000))
                    addState(intArrayOf(), ColorDrawable(Color.TRANSPARENT))
                }
                val tick = CheckBox(ctx)
                tick.isChecked = app.pkg in ticked
                tick.isClickable = false
                tick.isFocusable = false
                row.addView(tick)
                val image = ImageView(ctx)
                app.icon?.let { image.setImageDrawable(it) }
                row.addView(image, LinearLayout.LayoutParams(px(36), px(36)).apply {
                    setMargins(px(8), 0, px(8), 0)
                })
                val texts = LinearLayout(ctx)
                texts.orientation = LinearLayout.VERTICAL
                texts.addView(TextView(ctx).apply {
                    text = app.label
                    setTextColor(0xFF202020.toInt())
                    textSize = 16f
                })
                texts.addView(TextView(ctx).apply {
                    text = app.pkg
                    setTextColor(0xFF808080.toInt())
                    textSize = 12f
                })
                row.addView(texts)
                row.setOnClickListener {
                    if (!ticked.remove(app.pkg)) ticked.add(app.pkg)
                    tick.isChecked = app.pkg in ticked
                }
                rows.addView(row, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            }
        }
        fill()
        note("list ok")

        search?.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(e: Editable) {
                val query = e.toString().trim().lowercase()
                shown.clear()
                shown.addAll(all.filter {
                    query.isEmpty() || query in it.label.lowercase() || query in it.pkg.lowercase()
                })
                fill()
            }
        })

        val buttons = LinearLayout(ctx)
        buttons.orientation = LinearLayout.HORIZONTAL
        buttons.gravity = Gravity.END
        val cancel = Button(ctx, null, android.R.attr.borderlessButtonStyle)
        cancel.text = "Cancel"
        val start = Button(ctx, null, android.R.attr.borderlessButtonStyle)
        start.text = "Start"
        buttons.addView(cancel)
        buttons.addView(start)
        box.addView(buttons, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        cancel.setOnClickListener { finish("CANCEL") }
        start.setOnClickListener {
            val on = autostart?.isChecked ?: autostartAtStart
            println("AUTOSTART " + if (on) "on" else "off")
            finish("APPS " + ticked.joinToString(","))
        }
        note("views ready")

        dim.viewTreeObserver.addOnWindowFocusChangeListener { has -> note("window focus $has") }
        val keyboard = sys.getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager?
        search?.let { field ->
            // Done on the keyboard: close it and go to the list. The text field would do this by
            // itself in an app, but not in a process started with app_process.
            field.imeOptions = EditorInfo.IME_ACTION_DONE
            field.setOnEditorActionListener { _, _, _ ->
                note("keyboard closed: ${keyboard?.hideSoftInputFromWindow(field.windowToken, 0)}")
                field.clearFocus()
                rows.getChildAt(0)?.requestFocus()
                true
            }
            field.setOnClickListener { note("keyboard asked: ${keyboard?.showSoftInput(field, 0)}") }
        }

        // Window types that may get focus (keys and keyboard), tried in turn. Each one is shown
        // for a moment; the first one that gets focus stays.
        val types = intArrayOf(2017 /* status bar sub panel */, 2020 /* volume overlay */, 2008 /* system dialog */,
            2003 /* system alert */, 2010 /* system error */, 2009 /* keyguard dialog */, 2014 /* status bar panel */,
            2024 /* navigation bar panel */, 2002 /* phone */, 2007 /* priority phone */)
        fun params(type: Int) = WindowManager.LayoutParams(MATCH_PARENT, MATCH_PARENT, type,
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN, PixelFormat.TRANSLUCENT).apply {
            softInputMode = WindowManager.LayoutParams.SOFT_INPUT_ADJUST_PAN or
                WindowManager.LayoutParams.SOFT_INPUT_STATE_UNCHANGED
            title = "AynRamScript"
        }
        val handler = Handler(Looper.getMainLooper())
        var next = 0
        var firstShown = -1
        lateinit var tryNext: Runnable
        tryNext = Runnable {
            if (done) return@Runnable
            if (root != null && dim.hasWindowFocus()) {
                note("window type ${types[next - 1]} has focus, staying with it")
                rows.getChildAt(0)?.requestFocus()
                windowUp = true
                note("waiting for an answer")
                return@Runnable
            }
            if (root != null) {
                note("window type ${types[next - 1]} got no focus")
                try { wm.removeViewImmediate(dim) } catch (t: Throwable) { note("remove: $t") }
                root = null
            }
            while (next < types.size) {
                val type = types[next++]
                try {
                    wm.addView(dim, params(type))
                    root = dim
                    if (firstShown < 0) firstShown = type
                    note("window type $type shown")
                    handler.postDelayed(tryNext, 1500)
                    return@Runnable
                } catch (t: Throwable) {
                    note("window type $type refused: $t")
                }
            }
            note("no type got focus; showing the first one that worked without focus")
            if (firstShown < 0) {
                finish("ERROR")
                return@Runnable
            }
            try {
                wm.addView(dim, params(firstShown))
                root = dim
            } catch (t: Throwable) {
                trace("show", t)
                finish("ERROR")
            }
            windowUp = true
            note("waiting for an answer")
        }
        wm = sys.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        tryNext.run()
        Looper.loop()
    }
}
