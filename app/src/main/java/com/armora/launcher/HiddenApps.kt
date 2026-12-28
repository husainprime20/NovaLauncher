package com.armora.launcher

import android.content.Context

/**
 * Apps the user has hidden from the drawer, keyed by `package/activity`.
 *
 * Hiding only affects this launcher's own lists — the app stays installed and stays
 * launchable from Settings or the Play Store, which is what a launcher can honestly do
 * without a device-owner profile.
 */
object HiddenApps {

    private const val PREFS = "armora_hidden"
    private const val KEY = "keys"

    fun keys(context: Context): Set<String> =
        prefs(context).getStringSet(KEY, emptySet())?.toSet() ?: emptySet()

    fun isHidden(context: Context, key: String): Boolean = key in keys(context)

    fun hide(context: Context, key: String) {
        val updated = keys(context) + key
        write(context, updated)
    }

    fun unhide(context: Context, key: String) {
        val updated = keys(context) - key
        write(context, updated)
    }

    fun count(context: Context): Int = keys(context).size

    private fun write(context: Context, keys: Set<String>) {
        prefs(context).edit().putStringSet(KEY, keys).apply()
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
