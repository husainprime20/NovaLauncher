package com.armora.launcher

import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Shader
import kotlin.math.roundToInt

/**
 * Colour maths shared by every custom view, so a theme gradient is defined once:
 * [accent] at the head, [accent2] at the tail, and blends in between.
 */
object Gradients {

    /** Vertical two-stop gradient over `height` pixels. */
    fun vertical(top: Int, bottom: Int, height: Int): LinearGradient =
        LinearGradient(
            0f, 0f, 0f, height.coerceAtLeast(1).toFloat(),
            top, bottom, Shader.TileMode.CLAMP
        )

    /** Vertical three-stop gradient: head, blended middle, tail. */
    fun verticalThree(top: Int, bottom: Int, height: Int): LinearGradient {
        val h = height.coerceAtLeast(1).toFloat()
        return LinearGradient(
            0f, 0f, 0f, h,
            intArrayOf(top, blend(top, bottom, 0.5f), bottom),
            floatArrayOf(0f, 0.56f, 1f),
            Shader.TileMode.CLAMP
        )
    }

    /** Diagonal sheen band, used for the glass specular pass and the wallpaper. */
    fun diagonal(from: Int, to: Int, width: Int, height: Int): LinearGradient =
        LinearGradient(
            0f, 0f, width.coerceAtLeast(1).toFloat(), height.coerceAtLeast(1).toFloat(),
            from, to, Shader.TileMode.CLAMP
        )

    /** Head/tail pair, honouring the user's "gradient accents" setting. */
    fun accentPair(palette: Palette, gradients: Boolean): IntArray =
        if (gradients) intArrayOf(palette.accent, palette.accent2)
        else intArrayOf(palette.accent, palette.accent)

    fun withAlpha(color: Int, fraction: Float): Int {
        val alpha = (fraction * 255f).roundToInt().coerceIn(0, 255)
        return (color and 0x00FFFFFF) or (alpha shl 24)
    }

    /** Linear RGB mix; `fraction` 0 returns [a], 1 returns [b]. */
    fun blend(a: Int, b: Int, fraction: Float): Int {
        val f = fraction.coerceIn(0f, 1f)
        val r = (Color.red(a) + (Color.red(b) - Color.red(a)) * f).roundToInt().coerceIn(0, 255)
        val g = (Color.green(a) + (Color.green(b) - Color.green(a)) * f).roundToInt().coerceIn(0, 255)
        val bl = (Color.blue(a) + (Color.blue(b) - Color.blue(a)) * f).roundToInt().coerceIn(0, 255)
        return Color.rgb(r, g, bl)
    }
}
