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
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.drawable.Drawable

/**
 * Liquid glass: the blurred wallpaper sampled **in place** behind the panel, a dark
 * tint over it, a soft specular sheen and a hairline edge.
 *
 * The backdrop is a small, pre-blurred copy of the wallpaper. A [BitmapShader] with a
 * local matrix maps wallpaper coordinates to view coordinates, so the sheet shows the
 * part of the wallpaper that is actually behind it — not the whole image squeezed
 * into the panel — and the same bitmap can back several panels at once.
 */
class GlassDrawable(
    private val backdrop: Bitmap,
    private val screenWidth: Int,
    private val screenHeight: Int,
    tint: Int,
    private val border: Int,
    private val radius: Float,
    private val topOnly: Boolean,
    density: Float
) : Drawable() {

    private val shader = BitmapShader(backdrop, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP)
    private val matrix = Matrix()
    private val rect = RectF()
    private val path = Path()

    private val fillPaint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG).apply {
        this.shader = this@GlassDrawable.shader
    }
    private val tintPaint = Paint().apply { color = tint }
    private val sheenPaint = Paint()
    private val borderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = density
        color = border
    }

    override fun onBoundsChange(bounds: Rect) {
        rect.set(bounds)

        val sx = backdrop.width.toFloat() / screenWidth.coerceAtLeast(1)
        val sy = backdrop.height.toFloat() / screenHeight.coerceAtLeast(1)
        matrix.setScale(sx, sy)
        matrix.postTranslate(-bounds.left * sx, -bounds.top * sy)
        shader.setLocalMatrix(matrix)

        sheenPaint.shader = LinearGradient(
            0f, bounds.top.toFloat(),
            0f, bounds.top + bounds.height() * 0.55f,
            SHEEN, TRANSPARENT,
            Shader.TileMode.CLAMP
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
        canvas.save()
        canvas.clipPath(path)
        canvas.drawRect(rect, fillPaint)     // blurred wallpaper behind the panel
        canvas.drawRect(rect, tintPaint)     // dark tint so text stays legible
        canvas.drawRect(rect, sheenPaint)    // specular sheen across the top
        canvas.restore()
        canvas.drawPath(path, borderPaint)   // hairline edge, on top of the clip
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
