package com.armora.launcher

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BlurMaskFilter
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RadialGradient
import android.graphics.Rect
import android.graphics.Shader
import android.util.AttributeSet
import android.view.View
import kotlin.math.max

/**
 * The wallpaper: soft additive aurora ribbons over a two-tone gradient, finished
 * with a vignette so the corners settle into black.
 *
 * The ribbons are blurred strokes, which are expensive to rasterise — so the whole
 * thing is rendered **once** into a half-resolution bitmap whenever the size or the
 * palette changes, then blitted on every draw. Half resolution is invisible for
 * glows this soft and keeps the buffer around 2.5 MB at 1080x2400.
 */
class AuroraView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    private class Ribbon(
        /** Baseline height as a fraction of the view. */
        val yFraction: Float,
        /** How much the baseline rises from the left edge to the right. */
        val slope: Float,
        /** Wave amplitude, as a fraction of the view height. */
        val amplitudeFraction: Float,
        val thicknessDp: Float,
        val bend: Float
    )

    private var palette: Palette? = null
    private var aurora: Bitmap? = null
    private val dst = Rect()
    private val blit = Paint(Paint.FILTER_BITMAP_FLAG)

    /** Applies a theme; re-renders immediately (one-off cost) if the view is sized. */
    fun setPalette(newPalette: Palette) {
        if (palette == newPalette) return
        palette = newPalette
        renderNow()
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        dst.set(0, 0, w, h)
        renderNow()
    }

    private fun renderNow() {
        val w = width
        val h = height
        if (w <= 0 || h <= 0) return
        aurora?.recycle()
        aurora = render(w, h)
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val bitmap = aurora
        if (bitmap == null || bitmap.isRecycled) {
            canvas.drawColor(palette?.backgroundBottom ?: FALLBACK_BOTTOM)
            return
        }
        canvas.drawBitmap(bitmap, null, dst, blit)
    }

    private fun render(fullWidth: Int, fullHeight: Int): Bitmap {
        val active = palette ?: ThemePreset.ARMORA.palette()
        val bw = max(1, fullWidth / 2)
        val bh = max(1, fullHeight / 2)
        val bitmap = Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bitmap)
        val density = resources.displayMetrics.density * (bw.toFloat() / max(1, fullWidth))

        val w = bw.toFloat()
        val h = bh.toFloat()

        // 1. Base wash, with a midpoint blended between the two theme tones.
        val mid = blend(active.backgroundTop, active.backgroundBottom, 0.55f)
        val base = Paint().apply {
            shader = LinearGradient(
                0f, 0f, 0f, h,
                intArrayOf(active.backgroundTop, mid, active.backgroundBottom),
                floatArrayOf(0f, 0.55f, 1f),
                Shader.TileMode.CLAMP
            )
        }
        canvas.drawRect(0f, 0f, w, h, base)

        // 2. Aurora ribbons, added together so overlaps bloom instead of muddying.
        RIBBONS.forEachIndexed { index, ribbon ->
            val color = active.ribbons[index % active.ribbons.size]

            // Ribbons run diagonally, low on the left and high on the right, with a
            // wave riding on top of that baseline.
            fun baseline(xFraction: Float) =
                h * (ribbon.yFraction - ribbon.slope * (xFraction - 0.5f))

            val thickness = ribbon.thicknessDp * density
            val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                style = Paint.Style.STROKE
                strokeWidth = thickness
                strokeCap = Paint.Cap.ROUND
                this.color = color
                maskFilter = BlurMaskFilter(thickness * 0.55f, BlurMaskFilter.Blur.NORMAL)
                xfermode = PorterDuffXfermode(PorterDuff.Mode.ADD)
            }

            val amp = h * ribbon.amplitudeFraction
            val path = Path().apply {
                moveTo(w * -0.20f, baseline(-0.20f))
                cubicTo(
                    w * 0.15f, baseline(0.15f) - amp * ribbon.bend,
                    w * 0.42f, baseline(0.42f) + amp * 0.85f,
                    w * 0.62f, baseline(0.62f) - amp * 0.25f
                )
                cubicTo(
                    w * 0.80f, baseline(0.80f) - amp * 1.00f,
                    w * 1.05f, baseline(1.05f) + amp * 0.45f,
                    w * 1.20f, baseline(1.20f) - amp * 0.10f
                )
            }
            canvas.drawPath(path, paint)
        }

        // 3. Centre bloom for depth.
        val bloom = Paint().apply {
            shader = RadialGradient(
                w * 0.55f, h * 0.42f, max(w, h) * 0.72f,
                intArrayOf(active.bloom, 0x00000000),
                floatArrayOf(0f, 1f),
                Shader.TileMode.CLAMP
            )
        }
        canvas.drawRect(0f, 0f, w, h, bloom)

        // 4. Vignette and floor fade, so the dock and the wordmark sit on quiet ground.
        val vignette = Paint().apply {
            shader = RadialGradient(
                w * 0.5f, h * 0.42f, max(w, h) * 0.80f,
                intArrayOf(0x00000000, 0x66000000, 0xA6000000.toInt()),
                floatArrayOf(0f, 0.62f, 1f),
                Shader.TileMode.CLAMP
            )
        }
        canvas.drawRect(0f, 0f, w, h, vignette)

        val floor = Paint().apply {
            shader = LinearGradient(
                0f, h * 0.70f, 0f, h,
                intArrayOf(0x00000000, 0x99000000.toInt()),
                floatArrayOf(0f, 1f),
                Shader.TileMode.CLAMP
            )
        }
        canvas.drawRect(0f, h * 0.70f, w, h, floor)

        return bitmap
    }

    private fun blend(top: Int, bottom: Int, fraction: Float): Int {
        val r = (Color.red(top) + (Color.red(bottom) - Color.red(top)) * fraction).toInt()
        val g = (Color.green(top) + (Color.green(bottom) - Color.green(top)) * fraction).toInt()
        val b = (Color.blue(top) + (Color.blue(bottom) - Color.blue(top)) * fraction).toInt()
        return Color.rgb(r, g, b)
    }

    private companion object {
        const val FALLBACK_BOTTOM = 0xFF05060A.toInt()

        val RIBBONS = listOf(
            Ribbon(0.30f, 0.16f, 0.10f, 110f, 1.0f),
            Ribbon(0.44f, 0.20f, 0.12f, 140f, -0.8f),
            Ribbon(0.52f, 0.12f, 0.09f, 95f, 1.5f),
            Ribbon(0.66f, 0.22f, 0.13f, 150f, -1.2f),
            Ribbon(0.80f, 0.14f, 0.08f, 105f, 0.9f)
        )
    }
}
