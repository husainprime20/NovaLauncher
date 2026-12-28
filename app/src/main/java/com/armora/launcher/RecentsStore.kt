package com.armora.launcher

import android.content.Context

/**
 * Remembers which apps were launched last, newest first, so the dock can show
 * the ones you actually use. Backed by SharedPreferences — a handful of keys,
 * written once per app launch.
 */
object RecentsStore {

    private const val PREFS = "aetheron_recents"
    private const val KEY_RECENTS = "recents"
    private const val MAX_RECENTS = 8

    fun keys(context: Context): List<String> =
        prefs(context)
            .getString(KEY_RECENTS, "")
            .orEmpty()
            .split('\n')
            .filter { it.isNotBlank() }

    /** Moves [key] to the front of the recents list. */
    fun record(context: Context, key: String) {
        if (key.isBlank()) return
        val updated = keys(context).toMutableList()
        updated.remove(key)
        updated.add(0, key)
        while (updated.size > MAX_RECENTS) {
            updated.removeAt(updated.size - 1)
        }
        prefs(context).edit().putString(KEY_RECENTS, updated.joinToString("\n")).apply()
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
