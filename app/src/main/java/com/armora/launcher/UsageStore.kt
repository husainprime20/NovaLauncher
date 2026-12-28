package com.armora.launcher

import android.content.Context

/**
 * Launch counts per app, so the drawer can be sorted by what you actually use.
 *
 * Stored as `key=count` lines in one preference string: a single write per launch,
 * and no growth beyond the installed app count.
 */
object UsageStore {

    private const val PREFS = "armora_usage"
    private const val KEY = "counts"

    fun counts(context: Context): Map<String, Int> {
        val raw = prefs(context).getString(KEY, "").orEmpty()
        if (raw.isBlank()) return emptyMap()
        val result = HashMap<String, Int>()
        for (line in raw.split('\n')) {
            val separator = line.lastIndexOf('=')
            if (separator <= 0) continue
            val key = line.substring(0, separator)
            val value = line.substring(separator + 1).toIntOrNull() ?: continue
            result[key] = value
        }
        return result
    }

    fun record(context: Context, key: String) {
        if (key.isBlank()) return
        val all = counts(context).toMutableMap()
        all[key] = (all[key] ?: 0) + 1
        val encoded = all.entries.joinToString("\n") { "${it.key}=${it.value}" }
        prefs(context).edit().putString(KEY, encoded).apply()
    }

    fun clear(context: Context) {
        prefs(context).edit().remove(KEY).apply()
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
