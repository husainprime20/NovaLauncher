package com.armora.launcher

import android.content.Context
import android.content.Intent

/**
 * Starts an app and remembers it for the dock.
 *
 * Both the home dock and the drawer go through here so the recents list stays
 * consistent no matter where an app was launched from.
 */
object AppLauncher {

    /** Returns false when the app vanished between listing and tapping. */
    fun launch(context: Context, app: AppInfo): Boolean {
        RecentsStore.record(context, app.key)

        val intent = Intent(Intent.ACTION_MAIN).apply {
            addCategory(Intent.CATEGORY_LAUNCHER)
            setClassName(app.packageName, app.activityName)
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or
                Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED
        }

        return try {
            context.startActivity(intent)
            true
        } catch (t: Throwable) {
            false
        }
    }
}
