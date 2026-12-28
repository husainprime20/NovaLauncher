package com.armora.launcher

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ResolveInfo
import android.os.SystemClock
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.Locale

/**
 * Loads launchable apps.
 *
 * Everything here runs on [Dispatchers.IO]: querying PackageManager and decoding
 * app icons is the single most expensive thing a launcher does, and doing it on the
 * main thread is what makes most launchers stutter. Icons are decoded only for the
 * entries that survive the limit, so warming the dock with four apps does not pay
 * for a hundred icons.
 */
object AppRepository {

    private class Entry(
        val label: String,
        val packageName: String,
        val activityName: String
    )

    @Volatile
    private var cachedApps: List<AppInfo> = emptyList()

    @Volatile
    private var cachedAtMillis: Long = 0L

    /**
     * All launchable apps, alphabetically.
     *
     * The full list is cached for [CACHE_TTL_MS] so opening the drawer a second
     * time is instant. A small [limit] (the dock asking for three icons) is served
     * without populating the cache, and only decodes that many icons — otherwise
     * every cold start would pay for a hundred bitmap decodes it never shows.
     */
    suspend fun launchableApps(
        context: Context,
        limit: Int = Int.MAX_VALUE,
        forceRefresh: Boolean = false
    ): List<AppInfo> = withContext(Dispatchers.IO) {
        val now = SystemClock.elapsedRealtime()
        val snapshot = cachedApps
        if (!forceRefresh &&
            snapshot.isNotEmpty() &&
            now - cachedAtMillis < CACHE_TTL_MS
        ) {
            return@withContext if (limit >= snapshot.size) snapshot else snapshot.take(limit)
        }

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
        val entries = ArrayList<Entry>(resolved.size)

        for (info in resolved) {
            val activity = info.activityInfo ?: continue
            val packageName = activity.packageName ?: continue
            // A launcher must never list itself as an app to launch.
            if (packageName == ownPackage) continue

            val activityName = activity.name ?: ""
            val key = "$packageName/$activityName"
            if (!seen.add(key)) continue

            val label = resolveLabel(info, packageManager, activityName) ?: continue
            entries.add(Entry(label, packageName, activityName))
        }

        entries.sortBy { it.label.lowercase(Locale.getDefault()) }

        // Decode icons only for what will actually be shown; cache only full loads.
        val apps = entries.take(limit).map { toAppInfo(packageManager, it) }
        if (limit >= CACHE_MIN_SIZE) {
            cachedApps = apps
            cachedAtMillis = now
        }
        apps
    }

    /** Drops the cached list, e.g. after the user installs something new. */
    fun invalidateCache() {
        cachedApps = emptyList()
        cachedAtMillis = 0L
    }

    /**
     * Rebuilds [AppInfo]s for the given recents keys ("package/activity"),
     * preserving their order and silently dropping anything no longer installed.
     */
    suspend fun resolveApps(
        context: Context,
        keys: List<String>,
        limit: Int = Int.MAX_VALUE
    ): List<AppInfo> = withContext(Dispatchers.IO) {
        val packageManager = context.packageManager
        val ownPackage = context.packageName
        val apps = ArrayList<AppInfo>(keys.size)

        for (key in keys) {
            if (apps.size >= limit) break

            val separator = key.indexOf('/')
            if (separator <= 0 || separator == key.length - 1) continue

            val packageName = key.substring(0, separator)
            val activityName = key.substring(separator + 1)
            if (packageName == ownPackage) continue

            val intent = Intent(Intent.ACTION_MAIN).apply {
                addCategory(Intent.CATEGORY_LAUNCHER)
                setClassName(packageName, activityName)
            }

            val info = try {
                packageManager.resolveActivity(intent, 0)
            } catch (t: Throwable) {
                null
            } ?: continue

            apps.add(
                AppInfo(
                    label = resolveLabel(info, packageManager, activityName) ?: packageName,
                    packageName = packageName,
                    activityName = activityName,
                    icon = loadIcon(info, packageManager)
                )
            )
        }

        apps
    }

    private fun toAppInfo(packageManager: PackageManager, entry: Entry) = AppInfo(
        label = entry.label,
        packageName = entry.packageName,
        activityName = entry.activityName,
        icon = try {
            packageManager.getActivityIcon(
                ComponentName(entry.packageName, entry.activityName)
            )
        } catch (t: Throwable) {
            safeDefaultIcon(packageManager)
        }
    )

    private fun loadIcon(info: ResolveInfo, packageManager: PackageManager) =
        try {
            info.loadIcon(packageManager)
        } catch (t: Throwable) {
            safeDefaultIcon(packageManager)
        }

    private fun resolveLabel(
        info: ResolveInfo,
        packageManager: PackageManager,
        fallbackName: String?
    ): String? {
        val raw = try {
            info.loadLabel(packageManager)
        } catch (t: Throwable) {
            null
        }
        return (raw ?: fallbackName).toString().trim().ifEmpty { null }
    }

    private const val CACHE_TTL_MS = 60_000L

    /** A request at least this large is treated as "full list" and cached. */
    private const val CACHE_MIN_SIZE = 12

    private fun safeDefaultIcon(packageManager: PackageManager) =
        try {
            packageManager.defaultActivityIcon
        } catch (t: Throwable) {
            null
        }
}
