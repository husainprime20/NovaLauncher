package com.armora.launcher

import android.content.Context

/**
 * Apps the user pinned to the dock, in their chosen order.
 *
 * Pinned apps come first in the dock; anything left over is filled from recents, so a
 * fresh install still shows something useful instead of an empty bar.
 */
object DockStore {

    private const val PREFS = "armora_dock"
    private const val KEY = "pinned"

    const val MAX_PINNED = 3

    fun keys(context: Context): List<String> =
        prefs(context)
            .getString(KEY, "")
            .orEmpty()
            .split('\n')
            .filter { it.isNotBlank() }

    fun isPinned(context: Context, key: String): Boolean = key in keys(context)

    fun pin(context: Context, key: String) {
        if (key.isBlank()) return
        val updated = keys(context).toMutableList()
        updated.remove(key)
        updated.add(0, key)
        while (updated.size > MAX_PINNED) updated.removeAt(updated.size - 1)
        write(context, updated)
    }

    fun unpin(context: Context, key: String) {
        val updated = keys(context).toMutableList()
        updated.remove(key)
        write(context, updated)
    }

    fun toggle(context: Context, key: String): Boolean {
        if (isPinned(context, key)) {
            unpin(context, key)
            return false
        }
        pin(context, key)
        return true
    }

    fun clear(context: Context) {
        prefs(context).edit().remove(KEY).apply()
    }

    private fun write(context: Context, keys: List<String>) {
        prefs(context).edit().putString(KEY, keys.joinToString("\n")).apply()
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
