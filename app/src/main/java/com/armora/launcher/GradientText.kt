package com.armora.launcher

import android.content.Context
import android.graphics.Canvas
import android.util.AttributeSet
import androidx.appcompat.widget.AppCompatTextView

/**
 * A [AppCompatTextView] whose glyphs are filled with a vertical gradient.
 *
 * The shader is built in [onSizeChanged] (and when the stops change), never in
 * `onDraw`, so a gradient headline costs exactly one [android.graphics.LinearGradient]
 * per size or theme change. With a single stop pair of equal colours it is a plain
 * text colour, which is how the "gradient accents" setting turns it off.
 */
class GradientText @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null
) : AppCompatTextView(context, attrs) {

    private var top: Int? = null
    private var bottom: Int? = null
    private var glow: Int = 0
    private var glowRadius: Float = 0f

    fun setStops(top: Int, bottom: Int) {
        if (this.top == top && this.bottom == bottom) return
        this.top = top
        this.bottom = bottom
        buildShader()
        invalidate()
    }

    fun setGlow(color: Int, radiusPx: Float) {
        this.glow = color
        this.glowRadius = radiusPx
        applyGlow()
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        buildShader()
    }

    override fun onDraw(canvas: Canvas) {
        // The shader lives on the paint's Shader, and TextView draws with its own
        // TextPaint, so this is all that is needed.
        super.onDraw(canvas)
    }

    private fun buildShader() {
        val start = top ?: return
        val end = bottom ?: start
        if (start == end) {
            paint.shader = null
            setTextColor(start)
            return
        }
        paint.shader = Gradients.verticalThree(start, end, height)
    }

    private fun applyGlow() {
        if (glowRadius <= 0f) {
            setShadowLayer(0f, 0f, 0f, 0)
        } else {
            setShadowLayer(glowRadius, 0f, 0f, glow)
        }
    }
}
