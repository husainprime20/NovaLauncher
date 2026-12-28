package com.armora.launcher

import android.content.Context
import android.content.res.Configuration

/** Colour presets for the whole shell. */
enum class ThemePreset(val label: String) {
    ARMORA("Armora"),
    AETHERON("Aetheron"),
    SAKURA("Sakura"),
    ABYSS("Abyss"),
    EMBER("Ember")
}

/** What falls (or drifts) behind the icons. */
enum class EffectKind(val label: String) {
    STARS("Stars"),
    SNOW("Snow"),
    PETALS("Petals"),
    ORBS("Orbs"),
    NONE("None")
}

/** What the wallpaper is. */
enum class BackgroundSource(val label: String) {
    AURORA("Aurora"),
    SYSTEM("System")
}

/** Drawer ordering. */
enum class AppSort(val label: String) {
    NAME("Name"),
    USAGE("Most used")
}

/** Which clock the home screen shows. */
enum class ClockStyle(val label: String) {
    BOTH("Both"),
    DIGITAL("Digital"),
    ANALOG("Analog")
}

/** How saturated the wallpaper ribbons are. */
enum class ColorIntensity(val label: String, val scale: Float) {
    SOFT("Soft", 0.62f),
    RICH("Rich", 1f),
    VIVID("Vivid", 1.38f)
}

/** The character in the corner. (Not named `Companion`: that is a reserved Kotlin name.) */
enum class Mascot(val label: String) {
    ARMORA("Armora"),
    AETHERON("Aetheron"),
    NONE("None")
}

/**
 * Every colour the shell draws with, so a theme change is one object swap rather
 * than a resource reload. Panels and hairlines are applied in code
 * (`GradientDrawable`) because `@color` references in XML cannot change at runtime.
 */
data class Palette(
    val name: String,
    val backgroundTop: Int,
    val backgroundBottom: Int,
    val bloom: Int,
    val ribbons: List<Int>,
    /** Head of every accent gradient (wordmark, clock, selected chips). */
    val accent: Int,
    /** Tail of that gradient. Gradients are `accent -> accent2`. */
    val accent2: Int,
    val accentSoft: Int,
    val hairline: Int,
    /** Glass tint, top and bottom, so panels fade instead of sitting flat. */
    val tintTop: Int,
    val tintBottom: Int,
    val particle: Int,
    val glow: Int
)

fun ThemePreset.palette(): Palette = when (this) {
    ThemePreset.ARMORA -> Palette(
        name = label,
        backgroundTop = 0xFF0B0D14.toInt(),
        backgroundBottom = 0xFF05060A.toInt(),
        bloom = 0x33C9D3E6,
        ribbons = listOf(
            0x5CE6ECF7.toInt(), 0x4DB9C2D6.toInt(), 0x3BFFFFFF,
            0x3393A0B5.toInt(), 0x2BDCE3F0, 0x24AFC4E0
        ),
        accent = 0xFFF4F7FF.toInt(),
        accent2 = 0xFF9FB6D6.toInt(),
        accentSoft = 0xFF93A0B4.toInt(),
        hairline = 0x4DF2F5FA,
        tintTop = 0xE00D1220.toInt(),
        tintBottom = 0xD9060A12.toInt(),
        particle = 0xFFEAF1FF.toInt(),
        glow = 0x66C9D3E6
    )

    ThemePreset.AETHERON -> Palette(
        name = label,
        backgroundTop = 0xFF1A1030.toInt(),
        backgroundBottom = 0xFF050309.toInt(),
        bloom = 0x3DB98CFF,
        ribbons = listOf(
            0xB38B5CF6.toInt(), 0x8F7C3AED.toInt(), 0x99C084FC.toInt(),
            0x8B6D28D9.toInt(), 0x66933EA8.toInt(), 0x4D7C3AED.toInt()
        ),
        accent = 0xFFF1E4FF.toInt(),
        accent2 = 0xFF8B5CF6.toInt(),
        accentSoft = 0xFFA99BC4.toInt(),
        hairline = 0x66A47CFF,
        tintTop = 0xE0120A2A.toInt(),
        tintBottom = 0xD9050310.toInt(),
        particle = 0xFFEBE4FF.toInt(),
        glow = 0x7AB98CFF
    )

    ThemePreset.SAKURA -> Palette(
        name = label,
        backgroundTop = 0xFF1C0F17.toInt(),
        backgroundBottom = 0xFF0A0508.toInt(),
        bloom = 0x3DFFB7D5,
        ribbons = listOf(
            0x99FFB7D5.toInt(), 0x80FF8FB8.toInt(), 0x73FFDCE9,
            0x66E07AA8.toInt(), 0x55FFC9DC, 0x40FF9EC4
        ),
        accent = 0xFFFFF0F6.toInt(),
        accent2 = 0xFFFF7FB4.toInt(),
        accentSoft = 0xFFC79AAB.toInt(),
        hairline = 0x66FFB7D5,
        tintTop = 0xE01C0F1A.toInt(),
        tintBottom = 0xD9090409.toInt(),
        particle = 0xFFFFC9DC.toInt(),
        glow = 0x7AFFB7D5
    )

    ThemePreset.ABYSS -> Palette(
        name = label,
        backgroundTop = 0xFF04121A.toInt(),
        backgroundBottom = 0xFF02070A.toInt(),
        bloom = 0x3D67E8F9,
        ribbons = listOf(
            0x9922D3EE.toInt(), 0x8006B6D4.toInt(), 0x73A5F3FC.toInt(),
            0x660891B2.toInt(), 0x5589E5F5.toInt(), 0x4022D3EE
        ),
        accent = 0xFFE4FDFF.toInt(),
        accent2 = 0xFF22D3EE.toInt(),
        accentSoft = 0xFF7FB6C2.toInt(),
        hairline = 0x6667E8F9,
        tintTop = 0xE0041620.toInt(),
        tintBottom = 0xD902060A.toInt(),
        particle = 0xFFB8F4FF.toInt(),
        glow = 0x7A67E8F9
    )

    ThemePreset.EMBER -> Palette(
        name = label,
        backgroundTop = 0xFF1A0E08.toInt(),
        backgroundBottom = 0xFF0A0503.toInt(),
        bloom = 0x3DFFB067,
        ribbons = listOf(
            0x99FB923C.toInt(), 0x80F97316.toInt(), 0x73FDBA74.toInt(),
            0x66C2410C.toInt(), 0x55FED7AA, 0x40FB923C
        ),
        accent = 0xFFFFF3E8.toInt(),
        accent2 = 0xFFFB923C.toInt(),
        accentSoft = 0xFFC2A184.toInt(),
        hairline = 0x66FFB067,
        tintTop = 0xE01D1008.toInt(),
        tintBottom = 0xD90B0503.toInt(),
        particle = 0xFFFFCE9E.toInt(),
        glow = 0x7AFFB067
    )
}

/**
 * All user settings, in one SharedPreferences file.
 *
 * Reads are cheap enough to call from `onResume`; every setter applies
 * immediately so returning from settings re-themes the shell without a restart.
 */
object Prefs {

    private const val FILE = "armora_settings"

    private const val DEFAULT_SCALE = 0.9f
    private const val MIN_SCALE = 0.80f
    private const val MAX_SCALE = 1.05f

    private const val KEY_THEME = "theme"
    private const val KEY_EFFECT = "effect"
    private const val KEY_DENSITY = "density"
    private const val KEY_COMPANION = "companion"
    private const val KEY_COLUMNS = "columns"
    private const val KEY_CLOCK_24H = "clock_24h"
    private const val KEY_SHOW_DATE = "show_date"
    private const val KEY_SCALE = "ui_scale"
    private const val KEY_BACKGROUND = "background"
    private const val KEY_CLOCK_STYLE = "clock_style"
    private const val KEY_GRADIENTS = "gradients"
    private const val KEY_INTENSITY = "intensity"
    private const val KEY_SORT = "app_sort"
    private const val KEY_HINT_SEEN = "hint_seen"

    const val DENSITY_LOW = 0
    const val DENSITY_MEDIUM = 1
    const val DENSITY_HIGH = 2

    fun theme(context: Context): ThemePreset =
        readEnum(context, KEY_THEME, ThemePreset.ARMORA)

    fun setTheme(context: Context, value: ThemePreset) =
        write(context, KEY_THEME, value.name)

    fun effect(context: Context): EffectKind =
        readEnum(context, KEY_EFFECT, EffectKind.STARS)

    fun setEffect(context: Context, value: EffectKind) =
        write(context, KEY_EFFECT, value.name)

    fun density(context: Context): Int =
        prefs(context).getInt(KEY_DENSITY, DENSITY_LOW)

    fun setDensity(context: Context, value: Int) {
        prefs(context).edit().putInt(KEY_DENSITY, value.coerceIn(DENSITY_LOW, DENSITY_HIGH)).apply()
    }

    fun companion(context: Context): Mascot =
        readEnum(context, KEY_COMPANION, Mascot.ARMORA)

    fun setCompanion(context: Context, value: Mascot) =
        write(context, KEY_COMPANION, value.name)

    /** Grid columns in the drawer; 6 is the compact default. */
    fun columns(context: Context): Int =
        prefs(context).getInt(KEY_COLUMNS, 6).coerceIn(4, 7)

    fun setColumns(context: Context, value: Int) {
        prefs(context).edit().putInt(KEY_COLUMNS, value.coerceIn(4, 7)).apply()
    }

    fun clock24h(context: Context): Boolean =
        prefs(context).getBoolean(KEY_CLOCK_24H, true)

    fun setClock24h(context: Context, value: Boolean) =
        prefs(context).edit().putBoolean(KEY_CLOCK_24H, value).apply()

    fun showDate(context: Context): Boolean =
        prefs(context).getBoolean(KEY_SHOW_DATE, true)

    fun setShowDate(context: Context, value: Boolean) =
        prefs(context).edit().putBoolean(KEY_SHOW_DATE, value).apply()

    /**
     * Global UI zoom, applied by scaling the display density in [wrap]. 0.9 means
     * every dp and sp in the app renders at 90% — one number instead of editing
     * forty dimens.
     */
    fun uiScale(context: Context): Float =
        prefs(context).getFloat(KEY_SCALE, DEFAULT_SCALE).coerceIn(MIN_SCALE, MAX_SCALE)

    fun setUiScale(context: Context, value: Float) {
        prefs(context).edit()
            .putFloat(KEY_SCALE, value.coerceIn(MIN_SCALE, MAX_SCALE))
            .apply()
    }

    fun clockStyle(context: Context): ClockStyle =
        readEnum(context, KEY_CLOCK_STYLE, ClockStyle.BOTH)

    fun setClockStyle(context: Context, value: ClockStyle) =
        write(context, KEY_CLOCK_STYLE, value.name)

    /** Gradient accents everywhere (accent -> accent2) versus flat accent colour. */
    fun gradients(context: Context): Boolean =
        prefs(context).getBoolean(KEY_GRADIENTS, true)

    fun setGradients(context: Context, value: Boolean) =
        prefs(context).edit().putBoolean(KEY_GRADIENTS, value).apply()

    fun intensity(context: Context): ColorIntensity =
        readEnum(context, KEY_INTENSITY, ColorIntensity.RICH)

    fun setIntensity(context: Context, value: ColorIntensity) =
        write(context, KEY_INTENSITY, value.name)

    fun sort(context: Context): AppSort =
        readEnum(context, KEY_SORT, AppSort.NAME)

    fun setSort(context: Context, value: AppSort) =
        write(context, KEY_SORT, value.name)

    /** False until the drawer hint has been shown once and dismissed by use. */
    fun hintSeen(context: Context): Boolean =
        prefs(context).getBoolean(KEY_HINT_SEEN, false)

    fun setHintSeen(context: Context, value: Boolean) =
        prefs(context).edit().putBoolean(KEY_HINT_SEEN, value).apply()

    fun background(context: Context): BackgroundSource =
        readEnum(context, KEY_BACKGROUND, BackgroundSource.AURORA)

    fun setBackground(context: Context, value: BackgroundSource) =
        write(context, KEY_BACKGROUND, value.name)

    /**
     * Returns [base] with its density scaled by [uiScale]. Wrapping the activity
     * context re-scales every dp and sp in the app, including XML dimensions.
     */
    fun wrap(base: Context): Context {
        val scale = uiScale(base)
        if (scale == 1f) return base
        return try {
            val config = Configuration(base.resources.configuration)
            config.densityDpi = (config.densityDpi * scale).toInt()
            base.createConfigurationContext(config)
        } catch (t: Throwable) {
            base
        }
    }

    /** Restores every setting to its default. */
    fun reset(context: Context) {
        prefs(context).edit().clear().apply()
    }

    private inline fun <reified T : Enum<T>> readEnum(
        context: Context,
        key: String,
        fallback: T
    ): T {
        val raw = prefs(context).getString(key, null) ?: return fallback
        return try {
            enumValueOf<T>(raw)
        } catch (t: Throwable) {
            fallback
        }
    }

    private fun write(context: Context, key: String, value: String) {
        prefs(context).edit().putString(key, value).apply()
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)
}
