package com.armora.launcher

import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import kotlin.math.roundToInt

/**
 * Settings, built from three primitives: a section label, a row of choice chips,
 * and an action row. Everything is generated in code so the chips can be styled
 * with the live [Palette] instead of a static drawable.
 */
class SettingsActivity : AppCompatActivity() {

    private lateinit var container: LinearLayout
    private var palette: Palette = ThemePreset.ARMORA.palette()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)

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
                // The palette drives every colour on this screen, so rebuild it.
                palette = Prefs.theme(this).palette()
                findViewById<TextView>(R.id.settingsTitle).setTextColor(palette.accent)
                findViewById<TextView>(R.id.settingsDone).setTextColor(palette.accent)
                buildRows()
            }
        )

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
            options = Companion.values().map { it.label },
            selected = Prefs.companion(this).ordinal,
            onSelect = { index ->
                Prefs.setCompanion(this, Companion.values()[index])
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

        // ---- reset
        section("")
        val reset = TextView(this).apply {
            text = getString(R.string.reset_defaults)
            textSize = 10f
            letterSpacing = 0.18f
            gravity = Gravity.CENTER
            isClickable = true
            isFocusable = true
            setPadding(dp(6f), dp(12f), dp(6f), dp(12f))
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            background = GradientDrawable().apply {
                cornerRadius = dp(9f).toFloat()
                setColor(0x00000000)
                setStroke(dp(1f), palette.hairline)
            }
            setTextColor(palette.accentSoft)
            setOnClickListener {
                Prefs.reset(this@SettingsActivity)
                palette = Prefs.theme(this@SettingsActivity).palette()
                buildRows()
            }
        }
        container.addView(reset)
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
