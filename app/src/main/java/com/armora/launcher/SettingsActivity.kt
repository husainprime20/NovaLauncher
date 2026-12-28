package com.armora.launcher

import android.app.WallpaperManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.ImageView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.math.abs

/**
 * The launcher's own settings screen.
 *
 * Layout is a [RecyclerView] of [SettingsRow]s — section headers, choice chip groups,
 * switches and action rows — so every preference is a data row rather than a hand
 * placed view. All spacing and type come from `dimens.xml`, all colours from the live
 * [Palette], so a theme or zoom change is one `recreate()`.
 */
class SettingsActivity : AppCompatActivity() {

    private var palette: Palette = ThemePreset.ARMORA.palette()
    private lateinit var adapter: SettingsAdapter

    /** Zoom stops offered in the UI; index order must match the label list below. */
    private val scales = listOf(0.85f, 0.90f, 1.00f)

    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(Prefs.wrap(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        palette = Prefs.theme(this).palette()
        setContentView(R.layout.activity_settings)
        paintChrome()

        adapter = SettingsAdapter(
            palette = palette,
            gradients = Prefs.gradients(this),
            density = resources.displayMetrics.density,
            rows = buildRows().toMutableList(),
            onChoice = { row, index -> onChoice(row, index) },
            onToggle = { row, checked -> onToggle(row, checked) },
            onAction = { row -> onAction(row) }
        )

        findViewById<RecyclerView>(R.id.settingsList).apply {
            layoutManager = LinearLayoutManager(this@SettingsActivity)
            itemAnimator = null
            setHasFixedSize(false)
            adapter = this@SettingsActivity.adapter
        }
    }

    // ---------------------------------------------------------------- chrome

    private fun paintChrome() {
        window.statusBarColor = palette.backgroundBottom
        window.navigationBarColor = palette.backgroundBottom
        window.decorView.setBackgroundColor(palette.backgroundBottom)

        findViewById<ImageView>(R.id.backButton).apply {
            colorFilter = android.graphics.PorterDuffColorFilter(
                palette.accent,
                android.graphics.PorterDuff.Mode.SRC_IN
            )
            setOnClickListener { finish() }
        }
        findViewById<TextView>(R.id.settingsTitle).setTextColor(palette.accent)
        findViewById<View>(R.id.headerRule).setBackgroundColor(palette.hairline)
    }

    // ------------------------------------------------------------------ rows

    private fun buildRows(): List<SettingsRow> {
        val rows = ArrayList<SettingsRow>(24)

        rows += SettingsRow.Header(getString(R.string.section_appearance))
        rows += SettingsRow.Choice(
            key = KEY_THEME,
            title = getString(R.string.title_theme),
            options = ThemePreset.values().map { it.label },
            selected = Prefs.theme(this).ordinal
        )
        rows += SettingsRow.Choice(
            key = KEY_BACKGROUND,
            title = getString(R.string.title_background),
            options = BackgroundSource.values().map { it.label },
            selected = Prefs.background(this).ordinal
        )
        rows += SettingsRow.Choice(
            key = KEY_INTENSITY,
            title = getString(R.string.title_intensity),
            options = ColorIntensity.values().map { it.label },
            selected = Prefs.intensity(this).ordinal
        )
        rows += SettingsRow.Toggle(
            key = KEY_GRADIENTS,
            title = getString(R.string.title_gradients),
            subtitle = getString(R.string.subtitle_gradients),
            checked = Prefs.gradients(this)
        )

        rows += SettingsRow.Header(getString(R.string.section_motion))
        rows += SettingsRow.Choice(
            key = KEY_EFFECT,
            title = getString(R.string.title_effect),
            options = EffectKind.values().map { it.label },
            selected = Prefs.effect(this).ordinal
        )
        rows += SettingsRow.Choice(
            key = KEY_DENSITY,
            title = getString(R.string.title_density),
            options = listOf(
                getString(R.string.density_low),
                getString(R.string.density_medium),
                getString(R.string.density_high)
            ),
            selected = Prefs.density(this)
        )

        rows += SettingsRow.Header(getString(R.string.section_home))
        rows += SettingsRow.Choice(
            key = KEY_COMPANION,
            title = getString(R.string.title_companion),
            options = Mascot.values().map { it.label },
            selected = Prefs.companion(this).ordinal
        )
        rows += SettingsRow.Choice(
            key = KEY_COLUMNS,
            title = getString(R.string.title_columns),
            options = listOf("4", "5", "6", "7"),
            selected = (Prefs.columns(this) - 4).coerceIn(0, 3)
        )
        rows += SettingsRow.Choice(
            key = KEY_ZOOM,
            title = getString(R.string.title_zoom),
            options = listOf(
                getString(R.string.scale_85),
                getString(R.string.scale_90),
                getString(R.string.scale_100)
            ),
            selected = scales.indexOfFirst { abs(it - Prefs.uiScale(this)) < 0.01f }
                .let { if (it >= 0) it else 1 }
        )
        rows += SettingsRow.Choice(
            key = KEY_SORT,
            title = getString(R.string.title_sort),
            options = AppSort.values().map { it.label },
            selected = Prefs.sort(this).ordinal
        )
        rows += SettingsRow.Choice(
            key = KEY_CLOCK_STYLE,
            title = getString(R.string.title_clock_face),
            options = ClockStyle.values().map { it.label },
            selected = Prefs.clockStyle(this).ordinal
        )
        rows += SettingsRow.Toggle(
            key = KEY_CLOCK,
            title = getString(R.string.title_clock24),
            subtitle = getString(R.string.subtitle_clock24),
            checked = Prefs.clock24h(this)
        )
        rows += SettingsRow.Toggle(
            key = KEY_DATE,
            title = getString(R.string.title_show_date),
            subtitle = getString(R.string.subtitle_show_date),
            checked = Prefs.showDate(this)
        )

        rows += SettingsRow.Header(getString(R.string.section_advanced))
        rows += SettingsRow.Action(
            key = KEY_WALLPAPER,
            title = getString(R.string.title_wallpaper),
            subtitle = getString(R.string.subtitle_wallpaper)
        )
        rows += SettingsRow.Action(
            key = KEY_SYSTEM,
            title = getString(R.string.title_system_theme),
            subtitle = getString(R.string.subtitle_system_theme)
        )
        val hiddenCount = HiddenApps.count(this)
        rows += SettingsRow.Action(
            key = KEY_HIDDEN,
            title = getString(R.string.title_hidden_apps),
            subtitle = if (hiddenCount == 0) {
                getString(R.string.subtitle_hidden_none)
            } else {
                getString(R.string.subtitle_hidden_apps, hiddenCount)
            }
        )
        rows += SettingsRow.Action(
            key = KEY_ABOUT,
            title = getString(R.string.title_about),
            subtitle = getString(R.string.subtitle_about, versionName())
        )
        rows += SettingsRow.Action(
            key = KEY_RESET,
            title = getString(R.string.title_reset),
            subtitle = getString(R.string.subtitle_reset)
        )
        return rows
    }

    private fun refresh() {
        adapter.submit(buildRows())
    }

    // ------------------------------------------------------------- reactions

    private fun onChoice(row: SettingsRow.Choice, index: Int) {
        when (row.key) {
            KEY_THEME -> {
                Prefs.setTheme(this, ThemePreset.values()[index])
                // Palette is baked into the adapter and the window chrome.
                recreate()
            }
            KEY_BACKGROUND -> {
                Prefs.setBackground(this, BackgroundSource.values()[index])
                refresh()
            }
            KEY_EFFECT -> {
                Prefs.setEffect(this, EffectKind.values()[index])
                refresh()
            }
            KEY_DENSITY -> {
                Prefs.setDensity(this, index)
                refresh()
            }
            KEY_INTENSITY -> {
                Prefs.setIntensity(this, ColorIntensity.values()[index])
                refresh()
            }
            KEY_CLOCK_STYLE -> {
                Prefs.setClockStyle(this, ClockStyle.values()[index])
                refresh()
            }
            KEY_SORT -> {
                Prefs.setSort(this, AppSort.values()[index])
                refresh()
            }
            KEY_COMPANION -> {
                Prefs.setCompanion(this, Mascot.values()[index])
                refresh()
            }
            KEY_COLUMNS -> {
                Prefs.setColumns(this, index + 4)
                refresh()
            }
            KEY_ZOOM -> {
                Prefs.setUiScale(this, scales[index])
                // Density is baked into the activity context.
                recreate()
            }
        }
    }

    private fun onToggle(row: SettingsRow.Toggle, checked: Boolean) {
        when (row.key) {
            KEY_CLOCK -> Prefs.setClock24h(this, checked)
            KEY_DATE -> Prefs.setShowDate(this, checked)
            KEY_GRADIENTS -> {
                Prefs.setGradients(this, checked)
                // Chips are styled per instance, so the list repaints with the new fill.
                adapter.setGradients(checked)
                refresh()
            }
        }
        refresh()
    }

    private fun onAction(row: SettingsRow.Action) {
        when (row.key) {
            KEY_WALLPAPER -> applyThemeAsWallpaper()
            KEY_SYSTEM -> showSystemThemeInfo()
            KEY_HIDDEN -> showHiddenApps()
            KEY_ABOUT -> openAppInfo()
            KEY_RESET -> confirmReset()
        }
    }

    // --------------------------------------------------------------- actions

    /**
     * Renders the current palette off-screen with the same [AuroraView] that paints
     * the home screen, and pushes the result to the system wallpaper.
     */
    private fun applyThemeAsWallpaper() {
        val metrics = resources.displayMetrics
        val width = metrics.widthPixels.coerceAtLeast(1)
        val height = metrics.heightPixels.coerceAtLeast(1)

        val renderer = AuroraView(this)
        renderer.setPalette(palette)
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

    /**
     * Plain, honest explanation of the system-theme boundary: what needs ADB, root or
     * an edited system image, and why the launcher cannot do it alone.
     */
    private fun showSystemThemeInfo() {
        AlertDialog.Builder(this)
            .setTitle(R.string.title_system_theme)
            .setMessage(R.string.system_theme_body)
            .setPositiveButton(R.string.done, null)
            .show()
    }

    /** Lists hidden apps; tapping one puts it back in the drawer. */
    private fun showHiddenApps() {
        val keys = HiddenApps.keys(this)
        if (keys.isEmpty()) {
            AlertDialog.Builder(this)
                .setTitle(R.string.hidden_sheet_title)
                .setMessage(R.string.hidden_sheet_empty)
                .setPositiveButton(R.string.done, null)
                .show()
            return
        }

        lifecycleScope.launch {
            val apps = AppRepository.resolveApps(this@SettingsActivity, keys.toList(), keys.size)
            if (isFinishing || isDestroyed) return@launch

            if (apps.isEmpty()) {
                // Nothing installable left: clean the stale keys out.
                for (key in keys) HiddenApps.unhide(this@SettingsActivity, key)
                refresh()
                return@launch
            }

            AlertDialog.Builder(this@SettingsActivity)
                .setTitle(R.string.hidden_sheet_title)
                .setItems(apps.map { it.label }.toTypedArray()) { _, which ->
                    HiddenApps.unhide(this@SettingsActivity, apps[which].key)
                    Toast.makeText(this@SettingsActivity, R.string.unhidden_done, Toast.LENGTH_SHORT)
                        .show()
                    refresh()
                    if (HiddenApps.count(this@SettingsActivity) > 0) showHiddenApps()
                }
                .setNegativeButton(R.string.done, null)
                .show()
        }
    }

    private fun openAppInfo() {
        val intent = Intent(
            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.fromParts("package", packageName, null)
        )
        try {
            startActivity(intent)
        } catch (t: Throwable) {
            Toast.makeText(this, R.string.app_info, Toast.LENGTH_SHORT).show()
        }
    }

    private fun confirmReset() {
        AlertDialog.Builder(this)
            .setTitle(R.string.title_reset)
            .setMessage(R.string.reset_confirm)
            .setNegativeButton(R.string.cancel, null)
            .setPositiveButton(R.string.reset_defaults) { _, _ ->
                Prefs.reset(this)
                Toast.makeText(this, R.string.reset_done, Toast.LENGTH_SHORT).show()
                recreate()
            }
            .show()
    }

    private fun versionName(): String = try {
        packageManager.getPackageInfo(packageName, 0).versionName ?: ""
    } catch (t: Throwable) {
        ""
    }

    private companion object {
        const val KEY_THEME = "theme"
        const val KEY_BACKGROUND = "background"
        const val KEY_EFFECT = "effect"
        const val KEY_DENSITY = "density"
        const val KEY_COMPANION = "companion"
        const val KEY_COLUMNS = "columns"
        const val KEY_ZOOM = "zoom"
        const val KEY_INTENSITY = "intensity"
        const val KEY_GRADIENTS = "gradients"
        const val KEY_CLOCK_STYLE = "clock_style"
        const val KEY_SORT = "sort"
        const val KEY_HIDDEN = "hidden"
        const val KEY_CLOCK = "clock"
        const val KEY_DATE = "date"
        const val KEY_WALLPAPER = "wallpaper"
        const val KEY_SYSTEM = "system"
        const val KEY_ABOUT = "about"
        const val KEY_RESET = "reset"
    }
}
