package com.armora.launcher

import android.content.Intent
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.GestureDetector
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.animation.DecelerateInterpolator
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * The home screen: wallpaper, clock, companion, taskbar and the app drawer.
 *
 * The drawer is an overlay view inside this window rather than a second activity.
 * That is the single biggest responsiveness win for a launcher — opening the
 * drawer costs one `visibility` flip and two short animations instead of a window
 * creation, a theme resolution, a layout pass and a fresh app-list query. The list
 * itself is cached by [AppRepository], so only the very first open waits on
 * PackageManager, and even then the sheet animates immediately.
 */
class HomeActivity : AppCompatActivity() {

    private lateinit var aurora: AuroraView
    private lateinit var particles: ParticleView
    private lateinit var clockText: TextView
    private lateinit var dateText: TextView
    private lateinit var wordmark: TextView
    private lateinit var companion: ImageView
    private lateinit var dock: LinearLayout
    private lateinit var dockApps: LinearLayout
    private lateinit var dockDivider: View
    private lateinit var dockGridIcon: ImageView
    private lateinit var dockSettingsIcon: ImageView
    private lateinit var scrim: View
    private lateinit var sheet: LinearLayout
    private lateinit var sheetHandle: View
    private lateinit var sheetLabel: TextView
    private lateinit var grid: RecyclerView
    private lateinit var progress: View
    private lateinit var emptyHint: TextView

    private var palette: Palette = ThemePreset.ARMORA.palette()
    private var drawerOpen = false
    private var appsRequested = false
    private var use24Hour = true

    private val handler = Handler(Looper.getMainLooper())
    private val format24 = SimpleDateFormat("HH:mm", Locale.getDefault())
    private val format12 = SimpleDateFormat("h:mm", Locale.getDefault())
    private val dateFormat = SimpleDateFormat("EEEE, d MMMM", Locale.getDefault())

    private lateinit var backCallback: OnBackPressedCallback

    /** Re-renders the clock, then realigns itself to the next minute boundary. */
    private val ticker = object : Runnable {
        override fun run() {
            renderClock()
            scheduleNextTick()
        }
    }

    private val gestures: GestureDetector by lazy {
        GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onDown(e: MotionEvent): Boolean = true

            override fun onFling(
                e1: MotionEvent?,
                e2: MotionEvent,
                velocityX: Float,
                velocityY: Float
            ): Boolean {
                val start = e1 ?: return false
                val upwardDistance = start.y - e2.y
                val horizontalDrift = abs(start.x - e2.x)

                return if (upwardDistance > SWIPE_MIN_DISTANCE &&
                    velocityY < -SWIPE_MIN_VELOCITY &&
                    horizontalDrift < upwardDistance
                ) {
                    openDrawer()
                    true
                } else {
                    false
                }
            }
        })
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_home)

        aurora = findViewById(R.id.aurora)
        particles = findViewById(R.id.particles)
        clockText = findViewById(R.id.clockText)
        dateText = findViewById(R.id.dateText)
        wordmark = findViewById(R.id.wordmark)
        companion = findViewById(R.id.companion)
        dock = findViewById(R.id.dock)
        dockApps = findViewById(R.id.dockApps)
        dockDivider = findViewById(R.id.dockDivider)
        dockGridIcon = findViewById(R.id.dockGridIcon)
        dockSettingsIcon = findViewById(R.id.dockSettingsIcon)
        scrim = findViewById(R.id.scrim)
        sheet = findViewById(R.id.sheet)
        sheetHandle = findViewById(R.id.sheetHandle)
        sheetLabel = findViewById(R.id.sheetLabel)
        grid = findViewById(R.id.appGrid)
        progress = findViewById(R.id.drawerProgress)
        emptyHint = findViewById(R.id.drawerEmpty)

        grid.setHasFixedSize(true)
        grid.itemAnimator = null                 // entrance animation is per icon
        grid.setItemViewCacheSize(24)
        grid.recycledViewPool.setMaxRecycledViews(0, 24)

        backCallback = object : OnBackPressedCallback(false) {
            override fun handleOnBackPressed() = closeDrawer()
        }
        onBackPressedDispatcher.addCallback(this, backCallback)

        val root: View = findViewById(R.id.homeRoot)
        root.setOnTouchListener { _, event -> gestures.onTouchEvent(event) }

        findViewById<View>(R.id.dockGrid).setOnClickListener { openDrawer() }
        findViewById<View>(R.id.dockSettings).setOnClickListener {
            startActivity(Intent(this, SettingsActivity::class.java))
        }
        scrim.setOnClickListener { closeDrawer() }

        renderClock()
    }

    override fun onResume() {
        super.onResume()
        applyPreferences()
        renderClock()
        scheduleNextTick()
        particles.setAnimating(!drawerOpen)
        refreshDock()
    }

    override fun onPause() {
        handler.removeCallbacks(ticker)
        particles.setAnimating(false)
        super.onPause()
    }

    // ---------------------------------------------------------------- preferences

    /** Re-applies every setting, so returning from settings re-themes in place. */
    private fun applyPreferences() {
        palette = Prefs.theme(this).palette()
        use24Hour = Prefs.clock24h(this)

        aurora.setPalette(palette)
        particles.setEffect(Prefs.effect(this), Prefs.density(this), palette.particle)

        clockText.setTextColor(palette.accent)
        clockText.setShadowLayer(dp(18f).toFloat(), 0f, 0f, palette.glow)
        dateText.setTextColor(palette.accentSoft)
        dateText.visibility = if (Prefs.showDate(this)) View.VISIBLE else View.GONE
        wordmark.setTextColor(palette.accent)

        dock.background = glass(palette, dp(22f).toFloat(), squareTop = false)
        sheet.background = glass(palette, dp(26f).toFloat(), squareTop = true)
        scrim.setBackgroundColor(SCRIM_COLOR)

        dockDivider.setBackgroundColor(palette.hairline)
        sheetHandle.background = GradientDrawable().apply {
            cornerRadius = dp(2f).toFloat()
            setColor(palette.hairline)
        }
        dockGridIcon.setColorFilter(palette.accent)
        dockSettingsIcon.setColorFilter(palette.accent)
        sheetLabel.setTextColor(palette.accentSoft)
        emptyHint.setTextColor(palette.accentSoft)

        // Companion choice.
        when (Prefs.companion(this)) {
            Companion.ARMORA -> {
                companion.setImageResource(R.drawable.armora_mascot)
                companion.visibility = View.VISIBLE
            }
            Companion.AETHERON -> {
                companion.setImageResource(R.drawable.aetheron_mascot)
                companion.visibility = View.VISIBLE
            }
            Companion.NONE -> companion.visibility = View.GONE
        }

        // Grid density.
        val columns = Prefs.columns(this)
        val manager = grid.layoutManager as? GridLayoutManager
        if (manager == null || manager.spanCount != columns) {
            grid.layoutManager = GridLayoutManager(this, columns)
        }

        grid.adapter?.notifyDataSetChanged()
    }

    private fun glass(palette: Palette, radius: Float, squareTop: Boolean): GradientDrawable =
        GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            setColor(palette.panel)
            setStroke(dp(1f), palette.hairline)
            if (squareTop) {
                // Rounded top corners, square bottom: the sheet is anchored to the edge.
                cornerRadii = floatArrayOf(radius, radius, radius, radius, 0f, 0f, 0f, 0f)
            } else {
                cornerRadius = radius
            }
        }

    // ---------------------------------------------------------------------- dock

    /**
     * Fills the taskbar with the most recently launched apps, falling back to the
     * first few installed apps on a fresh install so the dock is never empty.
     */
    private fun refreshDock() {
        lifecycleScope.launch {
            val recents = RecentsStore.keys(this@HomeActivity)
            val apps = if (recents.isEmpty()) {
                AppRepository.launchableApps(this@HomeActivity, DOCK_SIZE)
            } else {
                AppRepository.resolveApps(this@HomeActivity, recents, DOCK_SIZE)
            }
            if (isFinishing || isDestroyed) return@launch
            renderDock(apps)
        }
    }

    private fun renderDock(apps: List<AppInfo>) {
        dockApps.removeAllViews()

        val slot = dp(38f)
        val icon = dp(21f)

        for (app in apps.take(DOCK_SIZE)) {
            val frame = FrameLayout(this).apply {
                layoutParams = LinearLayout.LayoutParams(slot, slot)
                background = ContextCompat.getDrawable(this@HomeActivity, R.drawable.bg_dock_slot)
                isClickable = true
                isFocusable = true
                contentDescription = app.label
            }
            frame.addView(
                ImageView(this).apply {
                    layoutParams = FrameLayout.LayoutParams(icon, icon, Gravity.CENTER)
                    setImageDrawable(app.icon)
                    contentDescription = null
                }
            )
            frame.setOnClickListener { launchApp(app) }
            dockApps.addView(frame)
        }
    }

    // -------------------------------------------------------------------- drawer

    private fun openDrawer() {
        if (drawerOpen) return
        drawerOpen = true
        backCallback.isEnabled = true
        particles.setAnimating(false)

        scrim.visibility = View.VISIBLE
        sheet.visibility = View.VISIBLE
        scrim.alpha = 0f
        sheet.translationY = sheet.height.toFloat()

        scrim.animate().alpha(1f).setDuration(SCRIM_MS).start()
        sheet.animate()
            .translationY(0f)
            .setDuration(SHEET_MS)
            .setInterpolator(DecelerateInterpolator(1.4f))
            .start()

        ensureAppsLoaded()
    }

    private fun closeDrawer() {
        if (!drawerOpen) return
        drawerOpen = false
        backCallback.isEnabled = false

        scrim.animate().alpha(0f).setDuration(SCRIM_MS).start()
        sheet.animate()
            .translationY(sheet.height.toFloat())
            .setDuration(SHEET_MS)
            .setInterpolator(DecelerateInterpolator(1.4f))
            .withEndAction { if (!drawerOpen) hideDrawerImmediately() }
            .start()
    }

    private fun hideDrawerImmediately() {
        scrim.visibility = View.INVISIBLE
        sheet.visibility = View.INVISIBLE
        sheet.translationY = 0f
        if (!drawerOpen) particles.setAnimating(true)
    }

    /**
     * Populates the grid at most once per process; the sheet animates immediately
     * regardless, so a first-run PackageManager query never blocks the open.
     */
    private fun ensureAppsLoaded() {
        if (appsRequested) return
        appsRequested = true

        lifecycleScope.launch {
            val apps = AppRepository.launchableApps(this@HomeActivity)
            if (isFinishing || isDestroyed) return@launch

            progress.visibility = View.GONE
            emptyHint.visibility = if (apps.isEmpty()) View.VISIBLE else View.GONE
            grid.adapter = AppAdapter(apps) { app -> launchApp(app) }
        }
    }

    // --------------------------------------------------------------------- clock

    private fun renderClock() {
        val now = Date()
        clockText.text = (if (use24Hour) format24 else format12).format(now)
        dateText.text = dateFormat.format(now).uppercase(Locale.getDefault())
    }

    private fun scheduleNextTick() {
        handler.removeCallbacks(ticker)
        val delay = MILLIS_PER_MINUTE - (System.currentTimeMillis() % MILLIS_PER_MINUTE) + 100L
        handler.postDelayed(ticker, delay)
    }

    // --------------------------------------------------------------------- misc

    private fun launchApp(app: AppInfo) {
        if (AppLauncher.launch(this, app)) {
            // The new app covers us; drop the drawer without an animation.
            drawerOpen = false
            backCallback.isEnabled = false
            hideDrawerImmediately()
        } else {
            Toast.makeText(this, getString(R.string.app_missing, app.label), Toast.LENGTH_SHORT)
                .show()
        }
    }

    private fun dp(value: Float): Int =
        (value * resources.displayMetrics.density).roundToInt()

    private companion object {
        const val SWIPE_MIN_DISTANCE = 110f
        const val SWIPE_MIN_VELOCITY = 550f
        const val MILLIS_PER_MINUTE = 60_000L

        const val DOCK_SIZE = 3
        const val SHEET_MS = 190L
        const val SCRIM_MS = 140L
        const val SCRIM_COLOR = 0xB305060A.toInt()
    }
}
