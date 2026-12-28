package com.litelauncher

import android.graphics.drawable.Drawable

/**
 * One launchable app, as shown in the drawer grid.
 *
 * [icon] is decoded off the main thread (see [AppRepository]) so the grid never
 * blocks on PackageManager while the user is scrolling into view.
 */
data class AppInfo(
    val label: String,
    val packageName: String,
    val activityName: String,
    val icon: Drawable?
)
