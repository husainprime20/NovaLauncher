package com.armora.launcher

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.util.AttributeSet
import android.view.View
import kotlin.math.abs
import kotlin.math.sin
import kotlin.random.Random

/**
 * The ambient layer: stars, snowfall, petals or glow orbs drifting behind the UI.
 *
 * Performance rules this view follows:
 *  - a hard 30 fps cap ([FRAME_MS]) — the particles are ambience, not gameplay, and
 *    running them at display refresh rate is what makes an emulator crawl;
 *  - no allocation inside [onDraw] (particles are mutated in place, colours are
 *    packed ints);
 *  - parallax depth so a few dozen particles read as a full field;
 *  - [setAnimating] so the activity can stop it in onPause or while the drawer is open.
 */
class ParticleView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    private class Particle {
        var x = 0f
        var y = 0f
        var size = 1f
        var speed = 0f
        var drift = 0f
        var phase = 0f
        var spin = 0f
        var depth = 1f
    }

    private val particles = ArrayList<Particle>(MAX_PARTICLES)
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val random = Random(20260128)

    private var kind = EffectKind.STARS
    private var targetCount = 20
    private var tint = Color.WHITE

    private var animating = true
    private var lastFrameNanos = 0L
    private var elapsedSeconds = 0f

    /** Applies the configured effect; reseeds only when something actually changed. */
    fun setEffect(effect: EffectKind, density: Int, color: Int) {
        val newCount = when (density) {
            Prefs.DENSITY_HIGH -> HIGH_COUNT
            Prefs.DENSITY_MEDIUM -> MEDIUM_COUNT
            else -> LOW_COUNT
        }
        if (effect == kind && newCount == targetCount && color == tint) return

        kind = effect
        targetCount = newCount
        tint = color
        seed(width, height)
        invalidate()
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        seed(w, h)
    }

    private fun seed(width: Int, height: Int) {
        particles.clear()
        if (width <= 0 || height <= 0 || kind == EffectKind.NONE) return

        val density = resources.displayMetrics.density
        repeat(targetCount) {
            val depth = 0.30f + random.nextFloat() * 0.70f   // parallax: far → near
            particles.add(
                Particle().apply {
                    x = random.nextFloat() * width
                    y = random.nextFloat() * height
                    this.depth = depth
                    phase = random.nextFloat() * TAU
                    size = when (kind) {
                        EffectKind.STARS -> (0.55f + random.nextFloat() * 1.15f) * density * depth
                        EffectKind.SNOW -> (0.70f + random.nextFloat() * 1.50f) * density * depth
                        EffectKind.PETALS -> (2.10f + random.nextFloat() * 2.30f) * density * depth
                        EffectKind.ORBS -> (2.40f + random.nextFloat() * 4.60f) * density * depth
                        EffectKind.NONE -> 0f
                    }
                    speed = when (kind) {
                        EffectKind.STARS -> (2f + random.nextFloat() * 5f) * density * depth
                        EffectKind.SNOW -> (15f + random.nextFloat() * 38f) * density * depth
                        EffectKind.PETALS -> (20f + random.nextFloat() * 44f) * density * depth
                        EffectKind.ORBS -> -(5f + random.nextFloat() * 15f) * density * depth
                        EffectKind.NONE -> 0f
                    }
                    drift = (random.nextFloat() - 0.5f) * 12f * density * depth
                    spin = (random.nextFloat() - 0.5f) * 2.4f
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
            ((now - lastFrameNanos) / 1_000_000_000f).coerceIn(0f, 0.08f)
        }
        lastFrameNanos = now
        elapsedSeconds += delta

        if (kind == EffectKind.NONE || particles.isEmpty()) return

        val w = width.toFloat()
        val h = height.toFloat()
        val swayAmount = 7f * resources.displayMetrics.density

        for (particle in particles) {
            particle.y += particle.speed * delta
            particle.x += (particle.drift + sin(elapsedSeconds * 0.8f + particle.phase) * swayAmount) * delta

            val margin = particle.size * 4f + 4f
            if (particle.y > h + margin) {
                particle.y = -margin
                particle.x = random.nextFloat() * w
            } else if (particle.y < -margin) {
                particle.y = h + margin
                particle.x = random.nextFloat() * w
            }
            if (particle.x < -margin) particle.x = w + margin
            if (particle.x > w + margin) particle.x = -margin

            drawParticle(canvas, particle)
        }

        if (animating) postInvalidateDelayed(FRAME_MS)
    }

    private fun drawParticle(canvas: Canvas, particle: Particle) {
        val baseAlpha = (0.35f + particle.depth * 0.65f)
        val density = resources.displayMetrics.density

        when (kind) {
            EffectKind.STARS -> {
                val twinkle = 0.40f + 0.60f * abs(sin(elapsedSeconds * 1.4f + particle.phase))
                paint.color = withAlpha(tint, baseAlpha * twinkle)
                canvas.drawCircle(particle.x, particle.y, particle.size, paint)
                if (particle.size > 1.15f * density) {
                    // A few larger stars get a sparkle cross.
                    val arm = particle.size * 2.6f
                    canvas.drawLine(particle.x - arm, particle.y, particle.x + arm, particle.y, paint)
                    canvas.drawLine(particle.x, particle.y - arm, particle.x, particle.y + arm, paint)
                }
            }

            EffectKind.SNOW -> {
                paint.color = withAlpha(tint, baseAlpha * 0.9f)
                if (particle.size > 1.2f * density) {
                    val arm = particle.size * 1.8f
                    canvas.drawLine(particle.x - arm, particle.y, particle.x + arm, particle.y, paint)
                    canvas.drawLine(particle.x, particle.y - arm, particle.x, particle.y + arm, paint)
                } else {
                    canvas.drawCircle(particle.x, particle.y, particle.size, paint)
                }
            }

            EffectKind.PETALS -> {
                val angle = (elapsedSeconds * 60f * particle.spin + particle.phase * 57f) % 360f
                canvas.save()
                canvas.rotate(angle, particle.x, particle.y)
                paint.color = withAlpha(tint, baseAlpha * 0.85f)
                canvas.drawOval(
                    particle.x - particle.size,
                    particle.y - particle.size * 0.52f,
                    particle.x + particle.size,
                    particle.y + particle.size * 0.52f,
                    paint
                )
                canvas.restore()
            }

            EffectKind.ORBS -> {
                paint.color = withAlpha(tint, baseAlpha * 0.22f)
                canvas.drawCircle(particle.x, particle.y, particle.size, paint)
                paint.color = withAlpha(tint, baseAlpha * 0.42f)
                canvas.drawCircle(particle.x, particle.y, particle.size * 0.45f, paint)
            }

            EffectKind.NONE -> Unit
        }
    }

    /** Pause/resume the ambience (backgrounded, or while the drawer is open). */
    fun setAnimating(on: Boolean) {
        if (animating == on) return
        animating = on
        if (on) {
            lastFrameNanos = 0L
            postInvalidateDelayed(FRAME_MS)
        }
    }

    private fun withAlpha(color: Int, fraction: Float): Int {
        val alpha = (fraction * 255f).toInt().coerceIn(0, 255)
        return Color.argb(alpha, Color.red(color), Color.green(color), Color.blue(color))
    }

    private companion object {
        const val FRAME_MS = 33L            // ~30 fps
        const val LOW_COUNT = 20
        const val MEDIUM_COUNT = 34
        const val HIGH_COUNT = 56
        const val MAX_PARTICLES = HIGH_COUNT
        const val TAU = 6.2831855f
    }
}
