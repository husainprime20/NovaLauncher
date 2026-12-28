package com.armora.launcher

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import android.os.Handler
import android.os.Looper
import android.util.AttributeSet
import android.view.View
import java.util.Calendar
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/**
 * The scalloped analog clock face: a twelve-petal rosette, numerals set inside the
 * rim, tapered hands and a gradient edge — the shape from the reference screenshot.
 *
 * Everything that depends on size or palette is built in [onSizeChanged] /
 * [applyTheme]: the rosette [Path], all shaders, the numeral positions and the paint
 * objects. [onDraw] only moves the hands, so a redraw is a handful of canvas calls and
 * zero allocations. It repaints once every five seconds (the minute hand moves 1.5°
 * in that time) and stops completely when detached or invisible.
 */
class AnalogClockView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    private var palette: Palette = ThemePreset.ARMORA.palette()
    private var gradient: Boolean = true

    private val face = Path()
    private val oval = RectF()

    private val haloPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val facePaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val innerRingPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
    }
    private val rimPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val numeralPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
    }
    private val hourPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val minutePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val hubPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val hubCorePaint = Paint(Paint.ANTI_ALIAS_FLAG)

    private var cx = 0f
    private var cy = 0f
    private var radius = 0f
    private var hourLength = 0f
    private var minuteLength = 0f
    private var numeralRadius = 0f
    private var numeralSize = 0f
    private var numeralBaseline = 0f

    /** x0,y0 of numeral 12, then 1..12 — filled in [onSizeChanged]. */
    private val numeralPositions = FloatArray(24)

    private var running = false
    private val handler = Handler(Looper.getMainLooper())
    private val ticker = object : Runnable {
        override fun run() {
            invalidate()
            handler.postDelayed(this, TICK_MS)
        }
    }

    fun setPalette(newPalette: Palette, gradients: Boolean = true) {
        if (palette == newPalette && gradient == gradients) return
        palette = newPalette
        gradient = gradients
        applyTheme()
        invalidate()
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        val size = min(w, h).toFloat()
        cx = w / 2f
        cy = h / 2f
        radius = size / 2f * 0.94f
        hourLength = radius * 0.46f
        minuteLength = radius * 0.66f
        numeralRadius = radius * 0.70f
        numeralSize = radius * 0.20f
        numeralBaseline = numeralSize * 0.35f

        buildRosette()
        buildNumerals()
        applyTheme()
        start()
    }

    private fun cosF(radians: Float): Float = cos(radians.toDouble()).toFloat()

    private fun sinF(radians: Float): Float = sin(radians.toDouble()).toFloat()

    /** Twelve quadratic petals; control radius 1.12R puts the peak back on R. */
    private fun buildRosette() {
        face.reset()
        val valley = radius * 0.92f
        val control = radius * 1.12f
        for (index in 0 until PETALS) {
            val a0 = angleOf(index)
            val a1 = angleOf(index + 1)
            val mid = (a0 + a1) / 2f
            val mx = cx + cosF(mid) * control
            val my = cy + sinF(mid) * control
            val vx = cx + cosF(a0) * valley
            val vy = cy + sinF(a0) * valley
            if (index == 0) face.moveTo(vx, vy)
            val ex = cx + cosF(a1) * valley
            val ey = cy + sinF(a1) * valley
            face.quadTo(mx, my, ex, ey)
        }
        face.close()
    }

    private fun buildNumerals() {
        for (index in 0 until 12) {
            val a = angleOf(index)
            numeralPositions[index * 2] = cx + cosF(a) * numeralRadius
            numeralPositions[index * 2 + 1] = cy + sinF(a) * numeralRadius
        }
        numeralPaint.textSize = numeralSize
    }

    private fun angleOf(step: Int): Float =
        (step.toFloat() / PETALS) * TWO_PI - (Math.PI / 2).toFloat()

    /** All shaders and paint colours for the current palette. */
    private fun applyTheme() {
        if (radius <= 0f) return
        val head = palette.accent
        val tail = if (gradient) palette.accent2 else palette.accent

        // Soft halo so the black face separates from a dark wallpaper.
        haloPaint.shader = RadialGradient(
            cx, cy, radius * 1.22f,
            intArrayOf(
                Gradients.withAlpha(tail, 0.16f),
                Gradients.withAlpha(head, 0.05f),
                0x00000000
            ),
            floatArrayOf(0f, 0.62f, 1f),
            Shader.TileMode.CLAMP
        )

        // Face: a vertical gradient that is lighter at the top, plus a corner lift.
        facePaint.shader = Gradients.verticalThree(
            Gradients.blend(palette.tintTop, head, 0.07f) or OPAQUE,
            Gradients.blend(palette.tintBottom, head, 0.02f) or OPAQUE,
            (radius * 2f).toInt()
        )

        rimPaint.strokeWidth = radius * 0.028f
        rimPaint.shader = Gradients.verticalThree(
            Gradients.withAlpha(head, 0.55f),
            Gradients.withAlpha(tail, 0.22f),
            (radius * 2f).toInt()
        )

        innerRingPaint.strokeWidth = radius * 0.006f
        innerRingPaint.color = Gradients.withAlpha(head, 0.10f)

        numeralPaint.color = Gradients.blend(head, palette.backgroundBottom, 0.06f)
        numeralPaint.alpha = 235

        hourPaint.strokeWidth = radius * 0.055f
        hourPaint.color = head
        hourPaint.alpha = 250

        minutePaint.strokeWidth = radius * 0.035f
        minutePaint.color = Gradients.blend(head, tail, 0.35f)
        minutePaint.alpha = 250

        hubPaint.color = head
        hubCorePaint.color = palette.backgroundBottom
    }

    override fun onDraw(canvas: Canvas) {
        if (radius <= 0f) return

        // 1. Halo behind the face (a plain rect, so no clip path needed).
        canvas.drawCircle(cx, cy, radius * 1.22f, haloPaint)

        // 2. The rosette itself.
        canvas.drawPath(face, facePaint)
        canvas.drawPath(face, rimPaint)

        // 3. Hairline inner ring for depth.
        oval.set(cx - radius * 0.80f, cy - radius * 0.80f, cx + radius * 0.80f, cy + radius * 0.80f)
        canvas.drawArc(oval, 0f, 360f, false, innerRingPaint)

        // 4. Numerals.
        for (index in 0 until 12) {
            val number = if (index == 0) 12 else index
            canvas.drawText(
                number.toString(),
                numeralPositions[index * 2],
                numeralPositions[index * 2 + 1] + numeralBaseline,
                numeralPaint
            )
        }

        // 5. Hands, from the current time (continuous, not stepped).
        val now = Calendar.getInstance()
        val minute = now.get(Calendar.MINUTE) + now.get(Calendar.SECOND) / 60f
        val hour = (now.get(Calendar.HOUR) % 12) + minute / 60f

        val hourAngle = (hour / 12f) * TWO_PI - (Math.PI / 2).toFloat()
        val minuteAngle = (minute / 60f) * TWO_PI - (Math.PI / 2).toFloat()

        canvas.drawLine(
            cx - cosF(hourAngle) * radius * 0.10f,
            cy - sinF(hourAngle) * radius * 0.10f,
            cx + cosF(hourAngle) * hourLength,
            cy + sinF(hourAngle) * hourLength,
            hourPaint
        )
        canvas.drawLine(
            cx,
            cy,
            cx + cosF(minuteAngle) * minuteLength,
            cy + sinF(minuteAngle) * minuteLength,
            minutePaint
        )

        // 6. Hub.
        canvas.drawCircle(cx, cy, radius * 0.055f, hubPaint)
        canvas.drawCircle(cx, cy, radius * 0.022f, hubCorePaint)
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        start()
    }

    override fun onDetachedFromWindow() {
        stop()
        super.onDetachedFromWindow()
    }

    override fun onVisibilityChanged(changedView: View, visibility: Int) {
        super.onVisibilityChanged(changedView, visibility)
        if (visibility == VISIBLE) start() else stop()
    }

    private fun start() {
        if (running || radius <= 0f) return
        running = true
        handler.postDelayed(ticker, TICK_MS)
    }

    private fun stop() {
        running = false
        handler.removeCallbacks(ticker)
    }

    private companion object {
        const val PETALS = 12
        const val TICK_MS = 5000L
        const val TWO_PI = (Math.PI * 2).toFloat()
        const val OPAQUE = 0xFF000000.toInt()
    }
}
