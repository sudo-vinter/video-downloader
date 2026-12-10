package io.github.sudovinter.videodownloader

import android.content.Context
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.LinearLayout
import android.widget.TextView

/** The desktop app's colors and a few building blocks. */
object Ui {
    val background = Color.parseColor("#0F1115")
    val panel = Color.parseColor("#1A1D24")
    val accent = Color.parseColor("#FF5A67")
    val text = Color.parseColor("#E8EAF0")
    val dim = Color.parseColor("#8A90A0")

    fun dp(context: Context, value: Int) = (value * context.resources.displayMetrics.density).toInt()

    fun rounded(context: Context, color: Int) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(context, 12).toFloat()
    }

    fun label(context: Context, value: String, size: Float = 15f, color: Int = text) = TextView(context).apply {
        text = value
        textSize = size
        setTextColor(color)
    }

    fun button(context: Context, value: String, primary: Boolean = false, click: () -> Unit) =
        label(context, value, 14f, if (primary) Color.WHITE else text).apply {
            gravity = Gravity.CENTER
            minHeight = dp(context, 44)
            minWidth = dp(context, 48)
            setPadding(dp(context, 14), 0, dp(context, 14), 0)
            background = rounded(context, if (primary) accent else panel)
            isClickable = true
            setOnClickListener { click() }
        }

    fun row(context: Context, vararg views: View) = LinearLayout(context).apply {
        gravity = Gravity.CENTER_VERTICAL
        isBaselineAligned = false
        views.forEachIndexed { i, v ->
            val p = v.layoutParams as? LinearLayout.LayoutParams ?: LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            if (i > 0) p.marginStart = dp(context, 8)
            addView(v, p)
        }
    }

    fun column(context: Context) = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }

    fun wide(top: Int = 0) = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = top }

    fun weight(view: View) = view.apply { layoutParams = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f) }
}
