package com.litelauncher

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.GestureDetector
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * The home screen.
 *
 * Registered in the manifest with HOME + LAUNCHER filters, which is what lets
 * Android offer it as a launcher choice. It paints an aurora wallpaper with slow
 * snow, a wordmark, a glow clock and a floating glass taskbar; an upward swipe (or
 * the grid key in the taskbar) opens [AppDrawerActivity].
 */
class HomeActivity : AppCompatActivity() {

    private lateinit var clockText: TextView
    private lateinit var dateText: TextView
    private lateinit var dockApps: LinearLayout
    private lateinit var snowView: SnowView

    private val handler = Handler(Looper.getMainLooper())
    private val timeFormat = SimpleDateFormat("HH:mm", Locale.getDefault())
    private val dateFormat = SimpleDateFormat("EEEE, d MMMM", Locale.getDefault())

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
                val upwardDistance = start.y - e2.y   // positive when the finger moves up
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

        clockText = findViewById(R.id.clockText)
        dateText = findViewById(R.id.dateText)
        snowView = findViewById(R.id.snow)
        dockApps = findViewById(R.id.dockApps)

        // Neon bloom on the clock, like the reference wallpaper's glow.
        clockText.setShadowLayer(dp(26f).toFloat(), 0f, 0f, CLOCK_GLOW)
        dateText.setShadowLayer(dp(12f).toFloat(), 0f, 0f, DATE_GLOW)

        val root: View = findViewById(R.id.homeRoot)
        root.setOnTouchListener { _, event -> gestures.onTouchEvent(event) }

        findViewById<View>(R.id.dockDrawerButton).setOnClickListener { openDrawer() }

        renderClock()
    }

    override fun onResume() {
        super.onResume()
        renderClock()
        scheduleNextTick()
        snowView.setAnimating(true)
        refreshDock()
    }

    override fun onPause() {
        handler.removeCallbacks(ticker)
        // Stop the snowfall while we are off screen: a launcher that keeps
        // animating in the background is a battery complaint waiting to happen.
        snowView.setAnimating(false)
        super.onPause()
    }

    /**
     * Fills the taskbar with the most recently launched apps, falling back to the
     * first few installed apps on a fresh install so the dock is never empty.
     */
    private fun refreshDock() {
        lifecycleScope.launch {
            val recents = RecentsStore.keys(this@HomeActivity)
            val apps = if (recents.isEmpty()) {
                AppRepository.loadLaunchableApps(this@HomeActivity, DOCK_SIZE)
            } else {
                AppRepository.resolveApps(this@HomeActivity, recents, DOCK_SIZE)
            }

            if (isFinishing || isDestroyed) return@launch
            renderDock(apps)
        }
    }

    private fun renderDock(apps: List<AppInfo>) {
        dockApps.removeAllViews()

        val slotSize = dp(DOCK_SLOT_DP)
        val iconSize = dp(DOCK_ICON_DP)

        for (app in apps.take(DOCK_SIZE)) {
            val slot = FrameLayout(this).apply {
                layoutParams = LinearLayout.LayoutParams(slotSize, slotSize)
                background = ContextCompat.getDrawable(this@HomeActivity, R.drawable.bg_dock_slot)
                isClickable = true
                isFocusable = true
                contentDescription = app.label
            }

            val icon = ImageView(this).apply {
                layoutParams = FrameLayout.LayoutParams(iconSize, iconSize, Gravity.CENTER)
                setImageDrawable(app.icon)
                contentDescription = null
            }

            slot.addView(icon)
            slot.setOnClickListener { launchApp(app) }
            dockApps.addView(slot)
        }
    }

    private fun launchApp(app: AppInfo) {
        if (!AppLauncher.launch(this, app)) {
            Toast.makeText(this, getString(R.string.app_missing, app.label), Toast.LENGTH_SHORT)
                .show()
        }
    }

    private fun openDrawer() {
        startActivity(Intent(this, AppDrawerActivity::class.java))
    }

    private fun renderClock() {
        val now = Date()
        clockText.text = timeFormat.format(now)
        dateText.text = dateFormat.format(now).uppercase(Locale.getDefault())
    }

    private fun scheduleNextTick() {
        handler.removeCallbacks(ticker)
        // Wake up just after the minute rolls over so the clock is never stale.
        val delay = MILLIS_PER_MINUTE - (System.currentTimeMillis() % MILLIS_PER_MINUTE) + 100L
        handler.postDelayed(ticker, delay)
    }

    private fun dp(value: Float): Int =
        (value * resources.displayMetrics.density).roundToInt()

    private companion object {
        const val SWIPE_MIN_DISTANCE = 120f
        const val SWIPE_MIN_VELOCITY = 600f
        const val MILLIS_PER_MINUTE = 60_000L

        const val DOCK_SIZE = 4
        const val DOCK_SLOT_DP = 42f
        const val DOCK_ICON_DP = 25f

        const val CLOCK_GLOW = 0x66B98CFF
        const val DATE_GLOW = 0x33A47CFF
    }
}
