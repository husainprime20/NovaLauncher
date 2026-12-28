package com.litelauncher

import android.os.Bundle
import android.view.View
import android.view.animation.DecelerateInterpolator
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.launch

/**
 * The app drawer: a glass sheet over the live home screen.
 *
 * The window is transparent, so only the sheet is drawn above a scrim that dims
 * the aurora behind it. Opening slides the sheet up on a Material-style
 * decelerate curve; tapping the scrim or pressing back slides it down before
 * finishing, so the animation is never cut off mid-frame.
 */
class AppDrawerActivity : AppCompatActivity() {

    private lateinit var scrim: View
    private lateinit var sheet: View
    private lateinit var grid: RecyclerView
    private lateinit var progress: ProgressBar
    private lateinit var emptyHint: TextView

    private var closing = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_drawer)

        scrim = findViewById(R.id.scrim)
        sheet = findViewById(R.id.sheet)
        grid = findViewById(R.id.appGrid)
        progress = findViewById(R.id.drawerProgress)
        emptyHint = findViewById(R.id.drawerEmpty)

        grid.layoutManager = GridLayoutManager(this, GRID_COLUMNS)
        grid.setHasFixedSize(true)
        grid.itemAnimator = null   // the per-icon entrance animation is enough

        scrim.setOnClickListener { closeDrawer() }

        onBackPressedDispatcher.addCallback(
            this,
            object : OnBackPressedCallback(true) {
                override fun handleOnBackPressed() {
                    closeDrawer()
                }
            }
        )

        // Park the sheet below the screen before the first frame so there is no flash.
        sheet.translationY = resources.displayMetrics.heightPixels.toFloat()

        loadApps()
    }

    private fun loadApps() {
        lifecycleScope.launch {
            val apps = AppRepository.loadLaunchableApps(this@AppDrawerActivity)

            // The activity may already be finishing if the user flicked away instantly.
            if (isFinishing || isDestroyed) return@launch

            progress.visibility = View.GONE
            emptyHint.visibility = if (apps.isEmpty()) View.VISIBLE else View.GONE
            grid.visibility = if (apps.isEmpty()) View.GONE else View.VISIBLE

            grid.adapter = AppAdapter(apps) { app -> launchApp(app) }
            animateSheetIn()
        }
    }

    private fun animateSheetIn() {
        scrim.animate()
            .alpha(1f)
            .setDuration(SCRIM_DURATION)
            .start()

        sheet.animate()
            .translationY(0f)
            .setDuration(SHEET_DURATION)
            .setInterpolator(DecelerateInterpolator(1.6f))
            .start()
    }

    private fun closeDrawer() {
        if (closing) return
        closing = true

        scrim.animate()
            .alpha(0f)
            .setDuration(SCRIM_DURATION)
            .start()

        sheet.animate()
            .translationY(resources.displayMetrics.heightPixels.toFloat())
            .setDuration(SHEET_DURATION)
            .setInterpolator(DecelerateInterpolator(1.6f))
            .withEndAction { finish() }
            .start()
    }

    private fun launchApp(app: AppInfo) {
        if (AppLauncher.launch(this, app)) {
            // Hand off without a close animation: the target app is already on top.
            finish()
        } else {
            Toast.makeText(this, getString(R.string.app_missing, app.label), Toast.LENGTH_SHORT)
                .show()
        }
    }

    private companion object {
        const val GRID_COLUMNS = 5
        const val SHEET_DURATION = 280L
        const val SCRIM_DURATION = 200L
    }
}
