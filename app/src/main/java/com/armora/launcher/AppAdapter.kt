package com.armora.launcher

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.animation.DecelerateInterpolator
import android.widget.ImageView
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import java.util.Locale

/**
 * Icon grid adapter with a staggered fade + rise entrance and in-place filtering.
 *
 * [filter] re-derives the visible list from the immutable [all] list, so the drawer
 * search costs one pass over the app names and no new package query. The animation is
 * plain [View.animate] (hardware-accelerated), and the per-item delay is capped so a
 * device with 150 apps does not spend four seconds animating.
 */
class AppAdapter(
    private val all: List<AppInfo>,
    private val onAppClick: (AppInfo) -> Unit,
    private val onAppLongClick: (AppInfo) -> Unit = {}
) : RecyclerView.Adapter<AppAdapter.AppViewHolder>() {

    private val shown = ArrayList<AppInfo>(all.size)
    private var query = ""
    private var lastAnimatedPosition = RecyclerView.NO_POSITION

    init {
        shown.addAll(all)
    }

    val isEmpty: Boolean get() = shown.isEmpty()

    class AppViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        val icon: ImageView = view.findViewById(R.id.appIcon)
        val label: TextView = view.findViewById(R.id.appLabel)
        val container: View = view.findViewById(R.id.appItem)
    }

    /** Filters on the app label; an empty query restores the full list. */
    fun filter(text: String) {
        val next = text.trim().lowercase(Locale.getDefault())
        if (next == query) return
        query = next

        shown.clear()
        if (next.isEmpty()) {
            shown.addAll(all)
        } else {
            for (app in all) {
                if (app.label.lowercase(Locale.getDefault()).contains(next)) shown.add(app)
            }
        }
        lastAnimatedPosition = RecyclerView.NO_POSITION
        notifyDataSetChanged()
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): AppViewHolder {
        val view = LayoutInflater.from(parent.context)
            .inflate(R.layout.item_app, parent, false)
        return AppViewHolder(view)
    }

    override fun getItemCount(): Int = shown.size

    override fun onBindViewHolder(holder: AppViewHolder, position: Int) {
        val app = shown[position]
        holder.label.text = app.label
        holder.icon.setImageDrawable(app.icon)
        holder.container.setOnClickListener { onAppClick(app) }
        holder.container.setOnLongClickListener {
            onAppLongClick(app)
            true
        }
        animateIn(holder.container, position)
    }

    private fun animateIn(view: View, position: Int) {
        // Only items scrolling into view for the first time animate; recycling
        // must not re-trigger the entrance.
        if (position <= lastAnimatedPosition) {
            view.alpha = 1f
            view.translationY = 0f
            return
        }
        lastAnimatedPosition = position

        val density = view.resources.displayMetrics.density
        view.alpha = 0f
        view.translationY = 18f * density
        view.animate()
            .alpha(1f)
            .translationY(0f)
            .setStartDelay(((position % 12) * 22L))
            .setDuration(240L)
            .setInterpolator(DecelerateInterpolator())
            .start()
    }
}
