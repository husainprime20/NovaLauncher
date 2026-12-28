package com.litelauncher

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.GestureDetector
import android.view.MotionEvent
import android.view.View
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs

/**
 * The home screen.
 *
 * Registered in the manifest with HOME + LAUNCHER filters, which is what lets
 * Android offer it as a launcher choice. It deliberately draws nothing but a
 * gradient, a clock and a drag handle: an upward swipe (or a tap on the handle)
 * opens [AppDrawerActivity].
 */
class HomeActivity : AppCompatActivity() {

    private lateinit var clockText: TextView
    private lateinit var dateText: TextView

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

        val root: View = findViewById(R.id.homeRoot)
        root.setOnTouchListener { _, event -> gestures.onTouchEvent(event) }

        findViewById<View>(R.id.swipeHandle).setOnClickListener { openDrawer() }

        renderClock()
    }

    override fun onResume() {
        super.onResume()
        renderClock()
        scheduleNextTick()
    }

    override fun onPause() {
        handler.removeCallbacks(ticker)
        super.onPause()
    }

    /** Called from the drawer when the user picks an app, so the clock is fresh. */
    fun refreshClock() {
        renderClock()
        scheduleNextTick()
    }

    private fun openDrawer() {
        startActivity(Intent(this, AppDrawerActivity::class.java))
    }

    private fun renderClock() {
        val now = Date()
        clockText.text = timeFormat.format(now)
        dateText.text = dateFormat.format(now)
    }

    private fun scheduleNextTick() {
        handler.removeCallbacks(ticker)
        // Wake up just after the minute rolls over so the clock is never a minute stale.
        val delay = MILLIS_PER_MINUTE - (System.currentTimeMillis() % MILLIS_PER_MINUTE) + 100L
        handler.postDelayed(ticker, delay)
    }

    private companion object {
        const val SWIPE_MIN_DISTANCE = 120f
        const val SWIPE_MIN_VELOCITY = 600f
        const val MILLIS_PER_MINUTE = 60_000L
    }
}
