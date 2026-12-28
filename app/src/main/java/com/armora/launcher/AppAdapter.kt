package com.armora.launcher

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.animation.DecelerateInterpolator
import android.widget.ImageView
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView

/**
 * Icon grid adapter with a staggered fade + rise entrance.
 *
 * The animation is plain [View.animate] (hardware-accelerated ViewPropertyAnimator)
 * rather than an animation library, and the per-item delay is capped so a device
 * with 150 apps does not spend four seconds animating.
 */
class AppAdapter(
    private val apps: List<AppInfo>,
    private val onAppClick: (AppInfo) -> Unit
) : RecyclerView.Adapter<AppAdapter.AppViewHolder>() {

    private var lastAnimatedPosition = RecyclerView.NO_POSITION

    class AppViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        val icon: ImageView = view.findViewById(R.id.appIcon)
        val label: TextView = view.findViewById(R.id.appLabel)
        val container: View = view.findViewById(R.id.appItem)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): AppViewHolder {
        val view = LayoutInflater.from(parent.context)
            .inflate(R.layout.item_app, parent, false)
        return AppViewHolder(view)
    }

    override fun getItemCount(): Int = apps.size

    override fun onBindViewHolder(holder: AppViewHolder, position: Int) {
        val app = apps[position]
        holder.label.text = app.label
        holder.icon.setImageDrawable(app.icon)
        holder.container.setOnClickListener { onAppClick(app) }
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
