package com.armora.launcher

import android.app.WallpaperManager
import android.content.Context
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.math.roundToInt

/**
 * Settings, built from three primitives: a section label, a row of choice chips, and
 * an action row. Everything is generated in code so the chips can be styled with the
 * live [Palette] instead of a static drawable.
 */
class SettingsActivity : AppCompatActivity() {

    private lateinit var container: LinearLayout
    private var palette: Palette = ThemePreset.ARMORA.palette()
    private var appliedScale = 1f

    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(Prefs.wrap(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)

        appliedScale = Prefs.uiScale(this)
        palette = Prefs.theme(this).palette()
        container = findViewById(R.id.settingsContainer)

        findViewById<TextView>(R.id.settingsTitle).apply {
            setTextColor(palette.accent)
            text = getString(R.string.settings_header)
        }
        findViewById<TextView>(R.id.settingsDone).apply {
            setTextColor(palette.accent)
            setOnClickListener { finish() }
        }

        buildRows()
    }

    private fun buildRows() {
        container.removeAllViews()

        // ---- theme
        section(getString(R.string.pref_theme))
        choice(
            options = ThemePreset.values().map { it.label },
            selected = Prefs.theme(this).ordinal,
            onSelect = { index ->
                Prefs.setTheme(this, ThemePreset.values()[index])
                palette = Prefs.theme(this).palette()
                findViewById<TextView>(R.id.settingsTitle).setTextColor(palette.accent)
                findViewById<TextView>(R.id.settingsDone).setTextColor(palette.accent)
                buildRows()
            }
        )

        // ---- background source
        section(getString(R.string.pref_background))
        choice(
            options = BackgroundSource.values().map { it.label },
            selected = Prefs.background(this).ordinal,
            onSelect = { index ->
                Prefs.setBackground(this, BackgroundSource.values()[index])
                buildRows()
            }
        )

        action(getString(R.string.action_apply_wallpaper)) { applyThemeAsWallpaper() }

        // ---- falling effect
        section(getString(R.string.pref_effect))
        choice(
            options = EffectKind.values().map { it.label },
            selected = Prefs.effect(this).ordinal,
            onSelect = { index ->
                Prefs.setEffect(this, EffectKind.values()[index])
                buildRows()
            }
        )

        section(getString(R.string.pref_density))
        choice(
            options = listOf(
                getString(R.string.density_low),
                getString(R.string.density_medium),
                getString(R.string.density_high)
            ),
            selected = Prefs.density(this),
            onSelect = { index ->
                Prefs.setDensity(this, index)
                buildRows()
            }
        )

        // ---- companion
        section(getString(R.string.pref_companion))
        choice(
            options = Mascot.values().map { it.label },
            selected = Prefs.companion(this).ordinal,
            onSelect = { index ->
                Prefs.setCompanion(this, Mascot.values()[index])
                buildRows()
            }
        )

        // ---- grid
        section(getString(R.string.pref_grid))
        val columns = listOf("4", "5", "6", "7")
        choice(
            options = columns,
            selected = (Prefs.columns(this) - 4).coerceIn(0, columns.size - 1),
            onSelect = { index ->
                Prefs.setColumns(this, index + 4)
                buildRows()
            }
        )

        // ---- zoom
        section(getString(R.string.pref_scale))
        val scales = listOf(0.85f, 0.9f, 1.0f)
        val selectedScale = scales.indexOfFirst { kotlin.math.abs(it - Prefs.uiScale(this)) < 0.01f }
        choice(
            options = listOf(
                getString(R.string.scale_85),
                getString(R.string.scale_90),
                getString(R.string.scale_100)
            ),
            selected = if (selectedScale >= 0) selectedScale else 1,
            onSelect = { index ->
                Prefs.setUiScale(this, scales[index])
                // Density is baked into the context, so the screen must be rebuilt.
                recreate()
            }
        )

        // ---- clock
        section(getString(R.string.pref_clock))
        choice(
            options = listOf(getString(R.string.clock_24h), getString(R.string.clock_12h)),
            selected = if (Prefs.clock24h(this)) 0 else 1,
            onSelect = { index ->
                Prefs.setClock24h(this, index == 0)
                buildRows()
            }
        )

        section(getString(R.string.pref_date))
        choice(
            options = listOf(getString(R.string.show), getString(R.string.hide)),
            selected = if (Prefs.showDate(this)) 0 else 1,
            onSelect = { index ->
                Prefs.setShowDate(this, index == 0)
                buildRows()
            }
        )

        // ---- reset + note
        section("")
        action(getString(R.string.reset_defaults)) {
            Prefs.reset(this@SettingsActivity)
            recreate()
        }
        note(getString(R.string.system_note))
    }

    /**
     * Renders the current palette off-screen with the same [AuroraView] that paints
     * the home screen, and pushes the result to the system wallpaper.
     */
    private fun applyThemeAsWallpaper() {
        val metrics = resources.displayMetrics
        val width = metrics.widthPixels.coerceAtLeast(1)
        val height = metrics.heightPixels.coerceAtLeast(1)

        val renderer = AuroraView(this)
        renderer.setPalette(Prefs.theme(this).palette())
        renderer.measure(
            View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY)
        )
        renderer.layout(0, 0, width, height)

        val bitmap = renderer.snapshot()
        if (bitmap == null) {
            Toast.makeText(this, R.string.wallpaper_failed, Toast.LENGTH_SHORT).show()
            return
        }

        lifecycleScope.launch {
            val applied = withContext(Dispatchers.IO) {
                try {
                    WallpaperManager.getInstance(this@SettingsActivity).setBitmap(bitmap)
                    true
                } catch (t: Throwable) {
                    false
                }
            }
            Toast.makeText(
                this@SettingsActivity,
                if (applied) R.string.wallpaper_applied else R.string.wallpaper_failed,
                Toast.LENGTH_SHORT
            ).show()
        }
    }

    private fun section(title: String) {
        val label = TextView(this).apply {
            text = title
            textSize = 9f
            letterSpacing = 0.3f
            setTextColor(palette.accentSoft)
            setPadding(0, dp(20f), 0, dp(8f))
        }
        container.addView(label)
    }

    private fun choice(options: List<String>, selected: Int, onSelect: (Int) -> Unit) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        }

        options.forEachIndexed { index, label ->
            val chip = TextView(this).apply {
                text = label
                textSize = 9.5f
                gravity = Gravity.CENTER
                isClickable = true
                isFocusable = true
                setPadding(dp(4f), dp(9f), dp(4f), dp(9f))
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                    .apply { marginEnd = dp(5f) }
                setOnClickListener { onSelect(index) }
            }
            styleChip(chip, index == selected)
            row.addView(chip)
        }

        container.addView(row)
    }

    private fun action(label: String, onClick: () -> Unit) {
        val button = TextView(this).apply {
            text = label
            textSize = 9.5f
            letterSpacing = 0.18f
            gravity = Gravity.CENTER
            isClickable = true
            isFocusable = true
            setPadding(dp(6f), dp(12f), dp(6f), dp(12f))
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply { topMargin = dp(8f) }
            background = GradientDrawable().apply {
                cornerRadius = dp(9f).toFloat()
                setColor(0x00000000)
                setStroke(dp(1f), palette.hairline)
            }
            setTextColor(palette.accent)
            setOnClickListener { onClick() }
        }
        container.addView(button)
    }

    private fun note(text: String) {
        val label = TextView(this).apply {
            this.text = text
            textSize = 8.5f
            setTextColor(palette.accentSoft)
            alpha = 0.75f
            setPadding(0, dp(16f), 0, dp(8f))
        }
        container.addView(label)
    }

    private fun styleChip(chip: TextView, selected: Boolean) {
        chip.background = GradientDrawable().apply {
            cornerRadius = dp(9f).toFloat()
            if (selected) {
                setColor(palette.accent)
                setStroke(dp(1f), palette.accent)
            } else {
                setColor(0x00000000)
                setStroke(dp(1f), palette.hairline)
            }
        }
        chip.setTextColor(if (selected) palette.backgroundBottom else palette.accentSoft)
    }

    private fun dp(value: Float): Int =
        (value * resources.displayMetrics.density).roundToInt()
}
