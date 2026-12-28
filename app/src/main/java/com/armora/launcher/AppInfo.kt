package com.armora.launcher

import android.graphics.drawable.Drawable

/**
 * One launchable app, as shown in the drawer grid or pinned in the dock.
 *
 * [icon] is decoded off the main thread (see [AppRepository]) so neither the
 * grid nor the dock ever blocks on PackageManager.
 */
data class AppInfo(
    val label: String,
    val packageName: String,
    val activityName: String,
    val icon: Drawable?
) {
    /** Stable identity used for the recents list. */
    val key: String get() = "$packageName/$activityName"
}
