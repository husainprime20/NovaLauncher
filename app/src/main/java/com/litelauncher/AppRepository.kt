package com.litelauncher

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.Locale

/**
 * Loads the set of launchable apps.
 *
 * Everything here runs on [Dispatchers.IO]: querying PackageManager and decoding
 * every app icon is the single most expensive thing a launcher does, and doing it
 * on the main thread is exactly what makes most launchers stutter.
 */
object AppRepository {

    suspend fun loadLaunchableApps(context: Context): List<AppInfo> =
        withContext(Dispatchers.IO) {
            val packageManager = context.packageManager
            val launcherIntent = Intent(Intent.ACTION_MAIN).apply {
                addCategory(Intent.CATEGORY_LAUNCHER)
            }

            val resolved = try {
                packageManager.queryIntentActivities(launcherIntent, 0)
            } catch (t: Throwable) {
                emptyList()
            }

            val ownPackage = context.packageName
            val seen = HashSet<String>(resolved.size)
            val apps = ArrayList<AppInfo>(resolved.size)

            for (info in resolved) {
                val activity = info.activityInfo ?: continue
                val packageName = activity.packageName ?: continue
                // A launcher must never list itself as an app to launch.
                if (packageName == ownPackage) continue

                val key = "$packageName/${activity.name}"
                if (!seen.add(key)) continue

                val label = (info.loadLabel(packageManager) ?: activity.name ?: packageName)
                    .toString()
                    .trim()
                if (label.isEmpty()) continue

                val icon = try {
                    info.loadIcon(packageManager)
                } catch (t: Throwable) {
                    safeDefaultIcon(packageManager)
                }

                apps.add(AppInfo(label, packageName, activity.name ?: "", icon))
            }

            // Alphabetical, locale-aware, case-insensitive — the grid is always sorted.
            apps.sortBy { it.label.lowercase(Locale.getDefault()) }
            apps
        }

    private fun safeDefaultIcon(packageManager: PackageManager) =
        try {
            packageManager.defaultActivityIcon
        } catch (t: Throwable) {
            null
        }
}
