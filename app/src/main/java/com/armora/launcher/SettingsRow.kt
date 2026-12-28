package com.armora.launcher

/**
 * One row in the settings list. A sealed hierarchy keeps the adapter honest: adding
 * a new kind of row is a compile error everywhere that has to handle it, rather than
 * a silently missing branch.
 */
sealed class SettingsRow {

    data class Header(val title: String) : SettingsRow()

    data class Choice(
        val key: String,
        val title: String,
        val options: List<String>,
        val selected: Int
    ) : SettingsRow()

    data class Toggle(
        val key: String,
        val title: String,
        val subtitle: String,
        val checked: Boolean
    ) : SettingsRow()

    data class Action(
        val key: String,
        val title: String,
        val subtitle: String
    ) : SettingsRow()
}
