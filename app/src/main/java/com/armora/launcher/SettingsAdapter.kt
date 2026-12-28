package com.armora.launcher

import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import kotlin.math.roundToInt

/**
 * Settings list: sections, choice chips, switches and action rows, all bound with the
 * live [Palette] so the settings screen re-themes with the launcher.
 */
class SettingsAdapter(
    private val palette: Palette,
    gradients: Boolean,
    private val density: Float,
    private val rows: MutableList<SettingsRow>,
    private val onChoice: (SettingsRow.Choice, Int) -> Unit,
    private val onToggle: (SettingsRow.Toggle, Boolean) -> Unit,
    private val onAction: (SettingsRow.Action) -> Unit
) : RecyclerView.Adapter<RecyclerView.ViewHolder>() {

    private var gradients: Boolean = gradients

    override fun getItemCount(): Int = rows.size

    /** Repaints the chips when the user flips the gradient setting. */
    fun setGradients(value: Boolean) {
        if (gradients == value) return
        gradients = value
        notifyDataSetChanged()
    }

    /** Swaps the row model in place so scroll position survives a value change. */
    fun submit(newRows: List<SettingsRow>) {
        rows.clear()
        rows.addAll(newRows)
        notifyDataSetChanged()
    }

    override fun getItemViewType(position: Int): Int = when (rows[position]) {
        is SettingsRow.Header -> TYPE_HEADER
        is SettingsRow.Choice -> TYPE_CHOICE
        is SettingsRow.Toggle -> TYPE_TOGGLE
        is SettingsRow.Action -> TYPE_ACTION
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): RecyclerView.ViewHolder {
        val inflater = LayoutInflater.from(parent.context)
        return when (viewType) {
            TYPE_HEADER -> HeaderHolder(inflater.inflate(R.layout.item_settings_header, parent, false))
            TYPE_CHOICE -> ChoiceHolder(inflater.inflate(R.layout.item_settings_choice, parent, false))
            TYPE_TOGGLE -> ToggleHolder(inflater.inflate(R.layout.item_settings_switch, parent, false))
            else -> ActionHolder(inflater.inflate(R.layout.item_settings_action, parent, false))
        }
    }

    override fun onBindViewHolder(holder: RecyclerView.ViewHolder, position: Int) {
        when (val row = rows[position]) {
            is SettingsRow.Header -> (holder as HeaderHolder).bind(row)
            is SettingsRow.Choice -> (holder as ChoiceHolder).bind(row)
            is SettingsRow.Toggle -> (holder as ToggleHolder).bind(row)
            is SettingsRow.Action -> (holder as ActionHolder).bind(row)
        }
    }

    private inner class HeaderHolder(view: View) : RecyclerView.ViewHolder(view) {
        private val title: TextView = view.findViewById(R.id.headerText)
        private val rule: View = view.findViewById(R.id.headerRule)

        fun bind(row: SettingsRow.Header) {
            title.text = row.title
            title.setTextColor(palette.accentSoft)
            // Rule fades out to the right instead of stopping abruptly.
            rule.background = GradientDrawable(
                GradientDrawable.Orientation.LEFT_RIGHT,
                intArrayOf(palette.hairline, Gradients.withAlpha(palette.accent2, 0.06f))
            )
        }
    }

    private inner class ChoiceHolder(view: View) : RecyclerView.ViewHolder(view) {
        private val title: TextView = view.findViewById(R.id.choiceTitle)
        private val container: LinearLayout = view.findViewById(R.id.chipContainer)

        fun bind(row: SettingsRow.Choice) {
            title.text = row.title
            title.setTextColor(palette.accent)
            container.removeAllViews()

            row.options.forEachIndexed { index, option ->
                val chip = TextView(container.context).apply {
                    text = option
                    textSize = 9.5f
                    gravity = Gravity.CENTER
                    isClickable = true
                    isFocusable = true
                    setPadding(dp(3f), dp(9f), dp(3f), dp(9f))
                    layoutParams = LinearLayout.LayoutParams(
                        0,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        1f
                    ).apply { marginEnd = dp(5f) }
                    setOnClickListener { onChoice(row, index) }
                }
                styleChip(chip, index == row.selected)
                container.addView(chip)
            }
        }
    }

    private inner class ToggleHolder(view: View) : RecyclerView.ViewHolder(view) {
        private val title: TextView = view.findViewById(R.id.switchTitle)
        private val subtitle: TextView = view.findViewById(R.id.switchSubtitle)
        private val toggle: androidx.appcompat.widget.SwitchCompat =
            view.findViewById(R.id.switchView)

        fun bind(row: SettingsRow.Toggle) {
            title.text = row.title
            title.setTextColor(palette.accent)
            subtitle.text = row.subtitle
            subtitle.setTextColor(palette.accentSoft)

            toggle.setOnCheckedChangeListener(null)
            toggle.isChecked = row.checked
            toggle.thumbTintList = android.content.res.ColorStateList
                .valueOf(if (row.checked) palette.accent else palette.accentSoft)
            toggle.trackTintList = android.content.res.ColorStateList
                .valueOf(withAlpha(palette.accent, if (row.checked) 0.55f else 0.22f))
            toggle.setOnCheckedChangeListener { _, checked -> onToggle(row, checked) }

            itemView.setOnClickListener {
                toggle.isChecked = !toggle.isChecked
            }
        }
    }

    private inner class ActionHolder(view: View) : RecyclerView.ViewHolder(view) {
        private val title: TextView = view.findViewById(R.id.actionTitle)
        private val subtitle: TextView = view.findViewById(R.id.actionSubtitle)
        private val chevron: ImageView = view.findViewById(R.id.actionChevron)

        fun bind(row: SettingsRow.Action) {
            title.text = row.title
            title.setTextColor(palette.accent)
            subtitle.text = row.subtitle
            subtitle.setTextColor(palette.accentSoft)
            chevron.setColorFilter(palette.accentSoft)
            itemView.setOnClickListener { onAction(row) }
        }
    }

    private fun styleChip(chip: TextView, selected: Boolean) {
        val pair = Gradients.accentPair(palette, gradients)
        val fill = if (selected) {
            GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                intArrayOf(pair[0], pair[1])
            )
        } else {
            GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                intArrayOf(
                    Gradients.withAlpha(palette.accent, 0.055f),
                    Gradients.withAlpha(palette.accent, 0.015f)
                )
            )
        }
        fill.cornerRadius = dp(10f).toFloat()
        fill.setStroke(
            dp(1f),
            if (selected) Gradients.withAlpha(pair[1], 0.85f) else palette.hairline
        )
        chip.background = fill
        chip.setTextColor(if (selected) palette.backgroundBottom else palette.accentSoft)
    }

    private fun withAlpha(color: Int, fraction: Float): Int =
        Gradients.withAlpha(color, fraction)

    private fun dp(value: Float): Int = (value * density).roundToInt()

    private companion object {
        const val TYPE_HEADER = 0
        const val TYPE_CHOICE = 1
        const val TYPE_TOGGLE = 2
        const val TYPE_ACTION = 3
    }
}
