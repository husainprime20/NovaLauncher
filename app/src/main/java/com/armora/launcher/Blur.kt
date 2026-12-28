package com.armora.launcher

import android.graphics.Bitmap

/**
 * Fast "gaussian enough" blur for frosted glass.
 *
 * The wallpaper is downscaled to a small sample, then run through three separable
 * box-blur passes — a close approximation of a gaussian at a fraction of the cost.
 * At the sample sizes used here (~150 px wide) the whole thing lands in single-digit
 * milliseconds, and the result is cached by [AuroraView] so it happens once per
 * palette/size change rather than once per frame or per drawer open.
 */
object Blur {

    fun blur(source: Bitmap, sampleWidth: Int, radius: Int, passes: Int = 3): Bitmap? {
        if (source.isRecycled || source.width <= 0 || source.height <= 0) return null

        val ratio = source.height.toFloat() / source.width
        val width = sampleWidth.coerceAtLeast(8).coerceAtMost(source.width)
        val height = (width * ratio).toInt().coerceAtLeast(8)

        val small = Bitmap.createScaledBitmap(source, width, height, true)
        val pixels = IntArray(width * height)
        small.getPixels(pixels, 0, width, 0, 0, width, height)
        if (small !== source) small.recycle()

        repeat(passes.coerceAtLeast(1)) {
            boxBlurHorizontal(pixels, width, height, radius)
            boxBlurVertical(pixels, width, height, radius)
        }

        val out = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        out.setPixels(pixels, 0, width, 0, 0, width, height)
        return out
    }

    private fun boxBlurHorizontal(pixels: IntArray, width: Int, height: Int, radius: Int) {
        val diameter = radius * 2 + 1
        val row = IntArray(width)

        for (y in 0 until height) {
            val base = y * width
            var a = 0
            var r = 0
            var g = 0
            var b = 0

            for (i in -radius..radius) {
                val p = pixels[base + i.coerceIn(0, width - 1)]
                a += (p ushr 24) and 0xFF
                r += (p shr 16) and 0xFF
                g += (p shr 8) and 0xFF
                b += p and 0xFF
            }

            for (x in 0 until width) {
                row[x] = (((a / diameter) shl 24) or
                    ((r / diameter) shl 16) or
                    ((g / diameter) shl 8) or
                    (b / diameter))

                val out = pixels[base + (x - radius).coerceIn(0, width - 1)]
                val incoming = pixels[base + (x + radius + 1).coerceIn(0, width - 1)]
                a += ((incoming ushr 24) and 0xFF) - ((out ushr 24) and 0xFF)
                r += ((incoming shr 16) and 0xFF) - ((out shr 16) and 0xFF)
                g += ((incoming shr 8) and 0xFF) - ((out shr 8) and 0xFF)
                b += (incoming and 0xFF) - (out and 0xFF)
            }

            System.arraycopy(row, 0, pixels, base, width)
        }
    }

    private fun boxBlurVertical(pixels: IntArray, width: Int, height: Int, radius: Int) {
        val diameter = radius * 2 + 1
        val column = IntArray(height)

        for (x in 0 until width) {
            var a = 0
            var r = 0
            var g = 0
            var b = 0

            for (i in -radius..radius) {
                val p = pixels[i.coerceIn(0, height - 1) * width + x]
                a += (p ushr 24) and 0xFF
                r += (p shr 16) and 0xFF
                g += (p shr 8) and 0xFF
                b += p and 0xFF
            }

            for (y in 0 until height) {
                column[y] = (((a / diameter) shl 24) or
                    ((r / diameter) shl 16) or
                    ((g / diameter) shl 8) or
                    (b / diameter))

                val out = pixels[(y - radius).coerceIn(0, height - 1) * width + x]
                val incoming = pixels[(y + radius + 1).coerceIn(0, height - 1) * width + x]
                a += ((incoming ushr 24) and 0xFF) - ((out ushr 24) and 0xFF)
                r += ((incoming shr 16) and 0xFF) - ((out shr 16) and 0xFF)
                g += ((incoming shr 8) and 0xFF) - ((out shr 8) and 0xFF)
                b += (incoming and 0xFF) - (out and 0xFF)
            }

            for (y in 0 until height) {
                pixels[y * width + x] = column[y]
            }
        }
    }
}
