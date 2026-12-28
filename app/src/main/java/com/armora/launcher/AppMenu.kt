package com.armora.launcher

import android.app.Dialog
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.roundToInt

/**
 * The long-press menu for an app: open, app info, pin to dock, hide from the drawer,
 * uninstall.
 *
 * Built in code rather than XML because every colour comes from the live [Palette] and
 * the pin label flips with the current state. It is a bottom-sheet-shaped [Dialog]: one
 * card, a header with the real icon, and one tappable row per action.
 */
object AppMenu {

    const val ACTION_OPEN = 0
    const val ACTION_INFO = 1
    const val ACTION_PIN = 2
    const val ACTION_PINNED = 3
    const val ACTION_HIDE = 4
    const val ACTION_UNINSTALL = 5

    fun show(
        context: Context,
        palette: Palette,
        app: AppInfo,
        pinned: Boolean,
        onAction: (Int) -> Unit
    ) {
        val density = context.resources.displayMetrics.density
        fun dp(value: Float): Int = (value * density).roundToInt()

        val dialog = Dialog(context)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)

        val card = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            background = GradientDrawable().apply {
                cornerRadius = dp(22f).toFloat()
                setColor(Gradients.blend(palette.backgroundTop, palette.accent, 0.05f))
                setStroke(dp(1f), palette.hairline)
            }
        }

        // ---- header: icon, label, package
        val header = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16f), dp(16f), dp(16f), dp(14f))
        }
        val icon = ImageView(context).apply {
            setImageDrawable(app.icon)
            layoutParams = LinearLayout.LayoutParams(dp(42f), dp(42f))
            contentDescription = null
        }
        val titles = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12f), 0, 0, 0)
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
        }
        titles.addView(TextView(context).apply {
            text = app.label
            setTextColor(palette.accent)
            textSize = 15f
            typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
        })
        titles.addView(TextView(context).apply {
            text = app.packageName
            setTextColor(palette.accentSoft)
            textSize = 9f
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            setPadding(0, dp(2f), 0, 0)
        })
        header.addView(icon)
        header.addView(titles)
        card.addView(header)
        card.addView(divider(context, palette, density))

        fun row(id: Int, title: String, subtitle: String, accent: Boolean = false) {
            val item = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(16f), dp(13f), dp(16f), dp(13f))
                isClickable = true
                isFocusable = true
                setOnClickListener {
                    dialog.dismiss()
                    onAction(id)
                }
            }
            item.addView(TextView(context).apply {
                text = title
                setTextColor(if (accent) palette.accent2 else palette.accent)
                textSize = 13f
            })
            item.addView(TextView(context).apply {
                text = subtitle
                setTextColor(palette.accentSoft)
                textSize = 9f
                setPadding(0, dp(2f), 0, 0)
            })
            card.addView(item)
        }

        row(ACTION_OPEN, context.getString(R.string.menu_open), context.getString(R.string.menu_open_sub))
        row(
            ACTION_INFO,
            context.getString(R.string.menu_app_info),
            context.getString(R.string.menu_app_info_sub)
        )
        if (pinned) {
            row(
                ACTION_PINNED,
                context.getString(R.string.menu_unpin),
                context.getString(R.string.menu_unpin_sub)
            )
        } else {
            row(ACTION_PIN, context.getString(R.string.menu_pin), context.getString(R.string.menu_pin_sub))
        }
        row(ACTION_HIDE, context.getString(R.string.menu_hide), context.getString(R.string.menu_hide_sub))

        card.addView(divider(context, palette, density))
        row(
            ACTION_UNINSTALL,
            context.getString(R.string.menu_uninstall),
            context.getString(R.string.menu_uninstall_sub),
            accent = true
        )

        val outer = FrameLayout(context).apply {
            setPadding(dp(12f), dp(12f), dp(12f), dp(12f))
            addView(
                card,
                FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                )
            )
        }

        dialog.setContentView(outer)
        dialog.window?.apply {
            setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
            setDimAmount(0.62f)
            setGravity(Gravity.BOTTOM)
            setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        }
        dialog.show()
    }

    private fun divider(context: Context, palette: Palette, density: Float): View =
        View(context).apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                (density).roundToInt().coerceAtLeast(1)
            )
            setBackgroundColor(palette.hairline)
        }
}
