package com.armora.launcher

import android.graphics.Bitmap
import android.graphics.BitmapShader
import android.graphics.Canvas
import android.graphics.ColorFilter
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.RadialGradient
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.drawable.Drawable

/**
 * Liquid glass: the blurred wallpaper sampled **in place** behind the panel, a
 * gradient tint over it, a specular sheen, a coloured rim and a soft outer glow.
 *
 * The backdrop is a small, pre-blurred copy of the wallpaper. A [BitmapShader] with a
 * local matrix maps wallpaper coordinates to view coordinates, so the sheet shows the
 * part of the wallpaper that is actually behind it — not the whole image squeezed
 * into the panel — and the same bitmap can back several panels at once.
 *
 * Every shader is rebuilt only in [onBoundsChange], i.e. once per layout or theme
 * change, so drawing a panel is a clip and five rect draws.
 */
class GlassDrawable(
    private val backdrop: Bitmap,
    private val screenWidth: Int,
    private val screenHeight: Int,
    private val tintTop: Int,
    private val tintBottom: Int,
    private val border: Int,
    private val glow: Int,
    private val radius: Float,
    private val topOnly: Boolean,
    density: Float
) : Drawable() {

    private val shader = BitmapShader(backdrop, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP)
    private val matrix = Matrix()
    private val rect = RectF()
    private val glowRect = RectF()
    private val path = Path()

    private val fillPaint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG).apply {
        this.shader = this@GlassDrawable.shader
    }
    private val tintPaint = Paint()
    private val sheenPaint = Paint()
    private val glowPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val borderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = density
        color = border
    }
    private val edgePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = density * 1.4f
        strokeCap = Paint.Cap.ROUND
    }

    override fun onBoundsChange(bounds: Rect) {
        rect.set(bounds)

        val sx = backdrop.width.toFloat() / screenWidth.coerceAtLeast(1)
        val sy = backdrop.height.toFloat() / screenHeight.coerceAtLeast(1)
        matrix.setScale(sx, sy)
        matrix.postTranslate(-bounds.left * sx, -bounds.top * sy)
        shader.setLocalMatrix(matrix)

        // Tint fades from a lifted top to a deeper bottom: the panel reads as glass,
        // not as a flat scrim.
        tintPaint.shader = LinearGradient(
            0f, bounds.top.toFloat(), 0f, bounds.bottom.toFloat(),
            tintTop, tintBottom,
            Shader.TileMode.CLAMP
        )

        sheenPaint.shader = LinearGradient(
            0f, bounds.top.toFloat(),
            0f, bounds.top + bounds.height() * 0.55f,
            SHEEN, TRANSPARENT,
            Shader.TileMode.CLAMP
        )

        // Warm/cool halo just outside the panel, in the accent colour.
        glowPaint.shader = RadialGradient(
            rect.centerX(), rect.centerY(), rect.width() * 0.62f,
            intArrayOf(glow, TRANSPARENT),
            floatArrayOf(0.72f, 1f),
            Shader.TileMode.CLAMP
        )

        edgePaint.shader = LinearGradient(
            bounds.left.toFloat(), 0f, bounds.right.toFloat(), 0f,
            intArrayOf(TRANSPARENT, glow, TRANSPARENT),
            floatArrayOf(0f, 0.5f, 1f),
            Shader.TileMode.CLAMP
        )

        val spread = bounds.height() * 0.10f
        glowRect.set(
            bounds.left - spread,
            bounds.top - spread,
            bounds.right + spread,
            bounds.bottom + spread
        )

        path.reset()
        if (topOnly) {
            // Rounded top corners, square bottom (anchored to the screen edge).
            path.addRoundRect(
                rect,
                floatArrayOf(radius, radius, radius, radius, 0f, 0f, 0f, 0f),
                Path.Direction.CW
            )
        } else {
            path.addRoundRect(rect, radius, radius, Path.Direction.CW)
        }
    }

    override fun draw(canvas: Canvas) {
        // Soft halo first, so it reads as light bleeding out of the glass.
        canvas.drawRoundRect(glowRect, radius + 14f, radius + 14f, glowPaint)

        canvas.save()
        canvas.clipPath(path)
        canvas.drawRect(rect, fillPaint)     // blurred wallpaper behind the panel
        canvas.drawRect(rect, tintPaint)     // gradient tint so text stays legible
        canvas.drawRect(rect, sheenPaint)    // specular sheen across the top
        canvas.restore()

        canvas.drawPath(path, borderPaint)   // hairline edge, on top of the clip

        // Accent catch-light along the top edge.
        canvas.drawLine(
            rect.left + radius, rect.top + borderPaint.strokeWidth / 2f,
            rect.right - radius, rect.top + borderPaint.strokeWidth / 2f,
            edgePaint
        )
    }

    override fun setAlpha(alpha: Int) {
        fillPaint.alpha = alpha
        tintPaint.alpha = alpha
        sheenPaint.alpha = alpha
    }

    override fun setColorFilter(colorFilter: ColorFilter?) = Unit

    override fun getOpacity(): Int = PixelFormat.TRANSLUCENT

    private companion object {
        const val SHEEN = 0x16FFFFFF
        const val TRANSPARENT = 0x00FFFFFF
    }
}
