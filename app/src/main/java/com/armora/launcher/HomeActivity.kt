package com.armora.launcher

import android.app.WallpaperManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.Editable
import android.text.TextWatcher
import android.view.GestureDetector
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.animation.DecelerateInterpolator
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * The home screen: wallpaper, clock, companion, taskbar and the app drawer.
 *
 * Two performance decisions shape this class:
 *  - the drawer is an overlay view in this window, so opening it costs a visibility
 *    flip and two short animations rather than an activity launch and an app query;
 *  - the glass panels share one small pre-blurred copy of the wallpaper, produced
 *    once per palette/size change, rather than blurring anything per frame.
 */
class HomeActivity : AppCompatActivity() {

    private lateinit var aurora: AuroraView
    private lateinit var particles: ParticleView
    private lateinit var analogClock: AnalogClockView
    private lateinit var clockText: GradientText
    private lateinit var dateText: GradientText
    private lateinit var wordmark: GradientText
    private lateinit var companion: ImageView
    private lateinit var dock: LinearLayout
    private lateinit var dockApps: LinearLayout
    private lateinit var dockDivider: View
    private lateinit var dockGridIcon: ImageView
    private lateinit var dockSettingsIcon: ImageView
    private lateinit var scrim: View
    private lateinit var sheet: LinearLayout
    private lateinit var sheetHandle: View
    private lateinit var sheetLabel: TextView
    private lateinit var grid: RecyclerView
    private lateinit var progress: View
    private lateinit var emptyHint: TextView
    private lateinit var searchBar: LinearLayout
    private lateinit var searchField: EditText
    private lateinit var searchIcon: ImageView

    private var palette: Palette = ThemePreset.ARMORA.palette()
    private var drawerOpen = false
    private var appsRequested = false
    private var use24Hour = true
    private var appliedScale = 1f
    private var glassSignature: String? = null
    private var appAdapter: AppAdapter? = null
    private var packageReceiverRegistered = false

    /** Refreshes the drawer when an app is installed, removed or updated. */
    private val packageReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            reloadApps()
        }
    }

    private val handler = Handler(Looper.getMainLooper())
    private val format24 = SimpleDateFormat("HH:mm", Locale.getDefault())
    private val format12 = SimpleDateFormat("h:mm", Locale.getDefault())
    private val dateFormat = SimpleDateFormat("EEEE, d MMMM", Locale.getDefault())

    private lateinit var backCallback: OnBackPressedCallback

    private val ticker = object : Runnable {
        override fun run() {
            renderClock()
            scheduleNextTick()
        }
    }

    private val gestures: GestureDetector by lazy {
        GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onDown(e: MotionEvent): Boolean = true

            override fun onFling(
                e1: MotionEvent?,
                e2: MotionEvent,
                velocityX: Float,
                velocityY: Float
            ): Boolean {
                val start = e1 ?: return false
                val upwardDistance = start.y - e2.y
                val horizontalDrift = abs(start.x - e2.x)

                return if (upwardDistance > SWIPE_MIN_DISTANCE &&
                    velocityY < -SWIPE_MIN_VELOCITY &&
                    horizontalDrift < upwardDistance
                ) {
                    openDrawer()
                    true
                } else {
                    false
                }
            }
        })
    }

    /** Applies the global UI zoom before anything is inflated. */
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(Prefs.wrap(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_home)

        appliedScale = Prefs.uiScale(this)

        aurora = findViewById(R.id.aurora)
        particles = findViewById(R.id.particles)
        analogClock = findViewById(R.id.analogClock)
        clockText = findViewById(R.id.clockText)
        dateText = findViewById(R.id.dateText)
        wordmark = findViewById(R.id.wordmark)
        companion = findViewById(R.id.companion)
        dock = findViewById(R.id.dock)
        dockApps = findViewById(R.id.dockApps)
        dockDivider = findViewById(R.id.dockDivider)
        dockGridIcon = findViewById(R.id.dockGridIcon)
        dockSettingsIcon = findViewById(R.id.dockSettingsIcon)
        scrim = findViewById(R.id.scrim)
        sheet = findViewById(R.id.sheet)
        sheetHandle = findViewById(R.id.sheetHandle)
        sheetLabel = findViewById(R.id.sheetLabel)
        grid = findViewById(R.id.appGrid)
        progress = findViewById(R.id.drawerProgress)
        emptyHint = findViewById(R.id.drawerEmpty)
        searchBar = findViewById(R.id.searchBar)
        searchField = findViewById(R.id.searchField)
        searchIcon = findViewById(R.id.searchIcon)

        grid.setHasFixedSize(true)
        grid.itemAnimator = null
        grid.setItemViewCacheSize(24)
        grid.recycledViewPool.setMaxRecycledViews(0, 24)

        backCallback = object : OnBackPressedCallback(false) {
            override fun handleOnBackPressed() = closeDrawer()
        }
        onBackPressedDispatcher.addCallback(this, backCallback)

        val root: View = findViewById(R.id.homeRoot)
        root.setOnTouchListener { _, event -> gestures.onTouchEvent(event) }

        findViewById<View>(R.id.dockGrid).setOnClickListener { openDrawer() }
        findViewById<View>(R.id.dockSettings).setOnClickListener {
            startActivity(Intent(this, SettingsActivity::class.java))
        }
        searchField.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit
            override fun afterTextChanged(s: Editable?) = applySearch(s?.toString().orEmpty())
        })
        searchField.setOnEditorActionListener { _, _, _ ->
            closeKeyboard()
            false
        }
        scrim.setOnClickListener { closeDrawer() }
        sheet.setOnClickListener { /* swallow taps so nothing launches behind the glass */ }

        // The sheet is full-height; keep its header clear of the status bar.
        ViewCompat.setOnApplyWindowInsetsListener(sheet) { view, insets ->
            val top = insets.getInsets(WindowInsetsCompat.Type.systemBars()).top
            view.setPadding(view.paddingLeft, top + dp(12f), view.paddingRight, view.paddingBottom)
            insets
        }

        renderClock()
    }

    override fun onResume() {
        super.onResume()

        // A zoom change only takes effect through the context, so rebuild if it moved.
        if (Prefs.uiScale(this) != appliedScale) {
            recreate()
            return
        }

        applyPreferences()
        renderClock()
        scheduleNextTick()
        particles.setAnimating(!drawerOpen)
        refreshDock()
        registerPackageReceiver()
    }

    override fun onPause() {
        handler.removeCallbacks(ticker)
        particles.setAnimating(false)
        unregisterPackageReceiver()
        super.onPause()
    }

    // ---------------------------------------------------------------- preferences

    private fun applyPreferences() {
        palette = Prefs.theme(this).palette()
        use24Hour = Prefs.clock24h(this)

        aurora.setPalette(palette)
        particles.setEffect(Prefs.effect(this), Prefs.density(this), palette.particle)

        val gradients = Prefs.gradients(this)
        val stops = Gradients.accentPair(palette, gradients)

        clockText.setStops(stops[0], stops[1])
        clockText.setGlow(palette.glow, dp(18f).toFloat())
        dateText.setStops(palette.accentSoft, Gradients.blend(palette.accentSoft, palette.accent2, 0.55f))
        wordmark.setStops(stops[0], stops[1])
        wordmark.setGlow(Gradients.withAlpha(palette.accent, 0.30f), dp(10f).toFloat())

        // Clock faces: analog rosette, digital time, or both.
        val style = Prefs.clockStyle(this)
        analogClock.visibility = if (style == ClockStyle.DIGITAL) View.GONE else View.VISIBLE
        clockText.visibility = if (style == ClockStyle.ANALOG) View.GONE else View.VISIBLE
        analogClock.setPalette(palette, gradients)
        dateText.visibility = if (Prefs.showDate(this)) View.VISIBLE else View.GONE

        aurora.setIntensity(Prefs.intensity(this).scale)

        scrim.setBackgroundColor(SCRIM_COLOR)
        dockDivider.setBackgroundColor(palette.hairline)
        sheetHandle.background = GradientDrawable().apply {
            cornerRadius = dp(2f).toFloat()
            setColor(palette.hairline)
        }
        dockGridIcon.setColorFilter(palette.accent)
        dockSettingsIcon.setColorFilter(palette.accent)
        sheetLabel.setTextColor(palette.accentSoft)
        emptyHint.setTextColor(palette.accentSoft)
        searchBar.background = GradientDrawable().apply {
            cornerRadius = dp(12f).toFloat()
            setColor(withAlpha(palette.accent, 0.07f))
            setStroke(dp(1f), palette.hairline)
        }
        searchIcon.setColorFilter(palette.accentSoft)
        searchField.setTextColor(palette.accent)
        searchField.setHintTextColor(palette.accentSoft)

        when (Prefs.companion(this)) {
            Mascot.ARMORA -> {
                companion.setImageResource(R.drawable.armora_mascot)
                companion.visibility = View.VISIBLE
            }
            Mascot.AETHERON -> {
                companion.setImageResource(R.drawable.aetheron_mascot)
                companion.visibility = View.VISIBLE
            }
            Mascot.NONE -> companion.visibility = View.GONE
        }

        val columns = Prefs.columns(this)
        val manager = grid.layoutManager as? GridLayoutManager
        if (manager == null || manager.spanCount != columns) {
            grid.layoutManager = GridLayoutManager(this, columns)
        }

        loadBackgroundSource()
        refreshGlass()
    }

    /**
     * Liquid glass for the sheet and the dock: one blurred copy of the wallpaper,
     * sampled in place by each panel.
     */
    private fun refreshGlass(force: Boolean = false) {
        val metrics = resources.displayMetrics
        val signature = "${palette.name}:${Prefs.background(this)}:${Prefs.intensity(this)}:" +
            "${metrics.widthPixels}x${metrics.heightPixels}"
        if (!force && signature == glassSignature && sheet.background != null) return

        val blurred = aurora.blurredSnapshot() ?: return
        glassSignature = signature

        val radius = dp(26f).toFloat()

        sheet.background = GlassDrawable(
            backdrop = blurred,
            screenWidth = metrics.widthPixels,
            screenHeight = metrics.heightPixels,
            tintTop = Gradients.withAlpha(palette.tintTop, 0.74f),
            tintBottom = Gradients.withAlpha(palette.tintBottom, 0.66f),
            border = palette.hairline,
            glow = Gradients.withAlpha(palette.accent2, 0.22f),
            radius = radius,
            topOnly = true,
            density = metrics.density
        )
        dock.background = GlassDrawable(
            backdrop = blurred,
            screenWidth = metrics.widthPixels,
            screenHeight = metrics.heightPixels,
            tintTop = Gradients.withAlpha(palette.tintTop, 0.70f),
            tintBottom = Gradients.withAlpha(palette.tintBottom, 0.60f),
            border = palette.hairline,
            glow = Gradients.withAlpha(palette.accent2, 0.26f),
            radius = dp(22f).toFloat(),
            topOnly = false,
            density = metrics.density
        )
    }

    /** Painted aurora, or the device's own wallpaper if the user picked it. */
    private fun loadBackgroundSource() {
        if (Prefs.background(this) == BackgroundSource.AURORA) {
            aurora.setExternalImage(null)
            return
        }

        lifecycleScope.launch {
            val bitmap = withContext(Dispatchers.IO) { readSystemWallpaper() }
            if (isFinishing || isDestroyed) return@launch
            if (bitmap != null) {
                aurora.setExternalImage(bitmap)
                refreshGlass(force = true)
            }
        }
    }

    private fun readSystemWallpaper(): Bitmap? = try {
        val drawable = WallpaperManager.getInstance(this).drawable
        if (drawable == null) {
            null
        } else {
            val intrinsicWidth = drawable.intrinsicWidth.coerceAtLeast(1)
            val intrinsicHeight = drawable.intrinsicHeight.coerceAtLeast(1)
            val scale = if (intrinsicWidth > MAX_WALLPAPER_WIDTH) {
                MAX_WALLPAPER_WIDTH.toFloat() / intrinsicWidth
            } else {
                1f
            }
            val width = (intrinsicWidth * scale).roundToInt().coerceAtLeast(1)
            val height = (intrinsicHeight * scale).roundToInt().coerceAtLeast(1)
            val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
            val canvas = Canvas(bitmap)
            drawable.setBounds(0, 0, width, height)
            drawable.draw(canvas)
            bitmap
        }
    } catch (t: Throwable) {
        null
    }

    // ---------------------------------------------------------------------- dock

    private fun refreshDock() {
        lifecycleScope.launch {
            val recents = RecentsStore.keys(this@HomeActivity)
            val apps = if (recents.isEmpty()) {
                AppRepository.launchableApps(this@HomeActivity, DOCK_SIZE)
            } else {
                AppRepository.resolveApps(this@HomeActivity, recents, DOCK_SIZE)
            }
            if (isFinishing || isDestroyed) return@launch
            renderDock(apps)
        }
    }

    private fun renderDock(apps: List<AppInfo>) {
        dockApps.removeAllViews()

        val slot = dp(38f)
        val icon = dp(21f)

        for (app in apps.take(DOCK_SIZE)) {
            val frame = FrameLayout(this).apply {
                layoutParams = LinearLayout.LayoutParams(slot, slot)
                background = ContextCompat.getDrawable(this@HomeActivity, R.drawable.bg_dock_slot)
                isClickable = true
                isFocusable = true
                contentDescription = app.label
            }
            frame.addView(
                ImageView(this).apply {
                    layoutParams = FrameLayout.LayoutParams(icon, icon, Gravity.CENTER)
                    setImageDrawable(app.icon)
                    contentDescription = null
                }
            )
            frame.setOnClickListener { launchApp(app) }
            dockApps.addView(frame)
        }
    }

    // -------------------------------------------------------------------- drawer

    private fun openDrawer() {
        if (drawerOpen) return
        drawerOpen = true
        backCallback.isEnabled = true
        particles.setAnimating(false)

        scrim.visibility = View.VISIBLE
        sheet.visibility = View.VISIBLE
        scrim.alpha = 0f
        sheet.translationY = sheet.height.toFloat()

        scrim.animate().alpha(1f).setDuration(SCRIM_MS).start()
        sheet.animate()
            .translationY(0f)
            .setDuration(SHEET_MS)
            .setInterpolator(DecelerateInterpolator(1.4f))
            .start()

        ensureAppsLoaded()
        applySearch(searchField.text?.toString().orEmpty())
    }

    private fun closeDrawer() {
        if (!drawerOpen) return
        drawerOpen = false
        backCallback.isEnabled = false

        scrim.animate().alpha(0f).setDuration(SCRIM_MS).start()
        sheet.animate()
            .translationY(sheet.height.toFloat())
            .setDuration(SHEET_MS)
            .setInterpolator(DecelerateInterpolator(1.4f))
            .withEndAction { if (!drawerOpen) hideDrawerImmediately() }
            .start()

        clearSearch()
    }

    private fun hideDrawerImmediately() {
        scrim.visibility = View.INVISIBLE
        sheet.visibility = View.INVISIBLE
        sheet.translationY = 0f
        if (!drawerOpen) particles.setAnimating(true)
    }

    private fun ensureAppsLoaded(force: Boolean = false) {
        if (appsRequested && !force) return
        appsRequested = true

        lifecycleScope.launch {
            val apps = AppRepository.launchableApps(this@HomeActivity, forceRefresh = force)
            if (isFinishing || isDestroyed) return@launch

            progress.visibility = View.GONE
            val adapter = AppAdapter(
                all = apps,
                onAppClick = { app -> launchApp(app) },
                onAppLongClick = { app -> showAppOptions(app) }
            )
            appAdapter = adapter
            grid.adapter = adapter

            emptyHint.text = getString(R.string.drawer_empty)
            emptyHint.visibility = if (adapter.isEmpty) View.VISIBLE else View.GONE
            applySearch(searchField.text?.toString().orEmpty())
        }
    }

    /** Re-queries the app list after an install, removal or update. */
    private fun reloadApps() {
        appsRequested = false
        appAdapter = null
        if (drawerOpen) {
            progress.visibility = View.VISIBLE
            ensureAppsLoaded(force = true)
        }
    }

    // ------------------------------------------------------------------- search

    /** Filters the grid in place and keeps the empty state honest. */
    private fun applySearch(query: String) {
        val adapter = appAdapter ?: return
        adapter.filter(query)

        emptyHint.text = getString(
            if (query.isBlank()) R.string.drawer_empty else R.string.no_results
        )
        emptyHint.visibility = if (adapter.isEmpty) View.VISIBLE else View.GONE
    }

    private fun clearSearch() {
        if (searchField.text?.isNotEmpty() == true) searchField.setText("")
        closeKeyboard()
        searchField.clearFocus()
    }

    private fun closeKeyboard() {
        val manager = getSystemService(Context.INPUT_METHOD_SERVICE) as? InputMethodManager
        manager?.hideSoftInputFromWindow(searchField.windowToken, 0)
    }

    // -------------------------------------------------------------- app options

    /** Long press: the two system actions a launcher can legally perform. */
    private fun showAppOptions(app: AppInfo) {
        val options = arrayOf(getString(R.string.app_info), getString(R.string.uninstall))
        AlertDialog.Builder(this)
            .setTitle(app.label)
            .setItems(options) { _, which ->
                when (which) {
                    0 -> startPackageIntent(
                        Intent(
                            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                            Uri.fromParts("package", app.packageName, null)
                        )
                    )
                    else -> startPackageIntent(
                        Intent(Intent.ACTION_DELETE, Uri.fromParts("package", app.packageName, null))
                    )
                }
            }
            .show()
    }

    private fun startPackageIntent(intent: Intent) {
        try {
            startActivity(intent)
        } catch (t: Throwable) {
            Toast.makeText(this, R.string.action_failed, Toast.LENGTH_SHORT).show()
        }
    }

    private fun registerPackageReceiver() {
        if (packageReceiverRegistered) return
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_PACKAGE_ADDED)
            addAction(Intent.ACTION_PACKAGE_REMOVED)
            addAction(Intent.ACTION_PACKAGE_CHANGED)
            addAction(Intent.ACTION_PACKAGE_REPLACED)
            addDataScheme("package")
        }
        try {
            ContextCompat.registerReceiver(
                this,
                packageReceiver,
                filter,
                ContextCompat.RECEIVER_NOT_EXPORTED
            )
            packageReceiverRegistered = true
        } catch (t: Throwable) {
            packageReceiverRegistered = false
        }
    }

    private fun unregisterPackageReceiver() {
        if (!packageReceiverRegistered) return
        try {
            unregisterReceiver(packageReceiver)
        } catch (t: Throwable) {
            // Already gone; nothing to undo.
        }
        packageReceiverRegistered = false
    }

    private fun withAlpha(color: Int, fraction: Float): Int =
        Gradients.withAlpha(color, fraction)

    // --------------------------------------------------------------------- clock

    private fun renderClock() {
        val now = Date()
        clockText.text = (if (use24Hour) format24 else format12).format(now)
        dateText.text = dateFormat.format(now).uppercase(Locale.getDefault())
    }

    private fun scheduleNextTick() {
        handler.removeCallbacks(ticker)
        val delay = MILLIS_PER_MINUTE - (System.currentTimeMillis() % MILLIS_PER_MINUTE) + 100L
        handler.postDelayed(ticker, delay)
    }

    // --------------------------------------------------------------------- misc

    private fun launchApp(app: AppInfo) {
        if (AppLauncher.launch(this, app)) {
            drawerOpen = false
            backCallback.isEnabled = false
            hideDrawerImmediately()
        } else {
            Toast.makeText(this, getString(R.string.app_missing, app.label), Toast.LENGTH_SHORT)
                .show()
        }
    }

    private fun dp(value: Float): Int =
        (value * resources.displayMetrics.density).roundToInt()

    private companion object {
        const val SWIPE_MIN_DISTANCE = 110f
        const val SWIPE_MIN_VELOCITY = 550f
        const val MILLIS_PER_MINUTE = 60_000L

        const val DOCK_SIZE = 3
        const val SHEET_MS = 190L
        const val SCRIM_MS = 140L
        const val SCRIM_COLOR = 0xB305060A.toInt()
        const val MAX_WALLPAPER_WIDTH = 1080
    }
}
