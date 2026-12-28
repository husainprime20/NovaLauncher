package com.litelauncher

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.util.AttributeSet
import android.view.View
import kotlin.math.abs
import kotlin.random.Random

/**
 * Drifting snow: a few dozen flakes, some round and some little asterisks,
 * falling with a slow drift.
 *
 * Deliberately cheap — no animation framework, no per-frame allocation. The view
 * advances positions in [onDraw] using the real frame delta and re-schedules
 * itself with [postInvalidateOnAnimation]; [setAnimating] lets the activity stop
 * it in onPause so a launcher sitting on screen is not draining battery.
 */
class SnowView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    private class Flake {
        var x = 0f
        var y = 0f
        var radius = 1f
        var speedY = 0f
        var speedX = 0f
        var alpha = 0
        var asterisk = false
        var arm = 0f
    }

    private val flakes = ArrayList<Flake>(FLAKE_COUNT)
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE }
    private val random = Random(20260101)
    private var lastFrameNanos = 0L
    private var animating = true

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        seedFlakes(w, h)
    }

    private fun seedFlakes(width: Int, height: Int) {
        flakes.clear()
        if (width <= 0 || height <= 0) return

        val density = resources.displayMetrics.density
        repeat(FLAKE_COUNT) {
            val asterisk = random.nextInt(100) < 18
            flakes.add(
                Flake().apply {
                    x = random.nextFloat() * width
                    y = random.nextFloat() * height
                    radius = (0.7f + random.nextFloat() * 1.5f) * density
                    arm = radius * 1.9f
                    speedY = (12f + random.nextFloat() * 34f) * density
                    speedX = (random.nextFloat() - 0.5f) * 9f * density
                    alpha = 34 + random.nextInt(120)
                    this.asterisk = asterisk
                }
            )
        }
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)

        val now = System.nanoTime()
        val delta = if (lastFrameNanos == 0L) {
            0f
        } else {
            ((now - lastFrameNanos) / 1_000_000_000f).coerceIn(0f, 0.05f)
        }
        lastFrameNanos = now

        val w = width.toFloat()
        val h = height.toFloat()

        for (flake in flakes) {
            flake.y += flake.speedY * delta
            flake.x += flake.speedX * delta

            if (flake.y - flake.arm > h) {
                flake.y = -flake.arm
                flake.x = random.nextFloat() * w
            }
            if (flake.x < -flake.arm) flake.x = w + flake.arm
            if (flake.x > w + flake.arm) flake.x = -flake.arm

            paint.color = Color.argb(flake.alpha, 235, 228, 255)

            if (flake.asterisk) {
                val a = flake.arm
                canvas.drawLine(flake.x - a, flake.y, flake.x + a, flake.y, paint)
                canvas.drawLine(flake.x, flake.y - a, flake.x, flake.y + a, paint)
                if (abs(flake.speedX) < 4f * resources.displayMetrics.density) {
                    // A third arm pair, so some flakes read as proper asterisks.
                    val d = a * 0.7f
                    canvas.drawLine(flake.x - d, flake.y - d, flake.x + d, flake.y + d, paint)
                    canvas.drawLine(flake.x - d, flake.y + d, flake.x + d, flake.y - d, paint)
                }
            } else {
                canvas.drawCircle(flake.x, flake.y, flake.radius, paint)
            }
        }

        if (animating) postInvalidateOnAnimation()
    }

    /** Pause the snowfall (e.g. while the launcher is in the background). */
    fun setAnimating(on: Boolean) {
        if (animating == on) return
        animating = on
        if (on) {
            lastFrameNanos = 0L
            postInvalidateOnAnimation()
        }
    }

    private companion object {
        const val FLAKE_COUNT = 46
    }
}
