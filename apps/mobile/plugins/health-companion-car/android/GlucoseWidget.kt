package com.saffist3r.healthcompanion.car

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.util.TypedValue
import android.widget.RemoteViews

/**
 * Home-screen widget with the live reading and trend arrow. Android Auto's widget panel
 * (18.x redesign) shows the phone's widgets next to Maps, so this is also the car widget.
 * Refreshed on every reading by CarGlucoseStore.update, and every 30 min by the system so
 * the "x min ago" line and the stale state stay true.
 */
class GlucoseWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        render(context, manager, ids)
    }

    companion object {
        private const val MUTED = 0xFF7C8AA5.toInt()

        fun refresh(context: Context) {
            val manager = AppWidgetManager.getInstance(context) ?: return
            val ids = manager.getAppWidgetIds(ComponentName(context, GlucoseWidget::class.java))
            if (ids.isNotEmpty()) render(context, manager, ids)
        }

        private fun render(context: Context, manager: AppWidgetManager, ids: IntArray) {
            val now = System.currentTimeMillis()
            val model = CarGlucoseModel.build(CarGlucoseStore.snapshot(context), now)
            val insight = model.insight
            val current = insight.current
            val unit = model.snapshot.unit
            val fr = CarGlucoseText.fr

            val views = RemoteViews(context.packageName, context.resources.getIdentifier("hc_glucose_widget", "layout", context.packageName))
            fun id(name: String) = context.resources.getIdentifier(name, "id", context.packageName)

            if (current == null) {
                views.setTextViewText(id("hc_widget_value"), "--")
                views.setTextColor(id("hc_widget_value"), MUTED)
                views.setTextViewText(id("hc_widget_arrow"), "")
                views.setTextViewText(id("hc_widget_meta"), if (fr) "En attente de CamAPS" else "Waiting for CamAPS")
            } else {
                val color = CarGlucoseArt.zoneColor(model.zone)
                views.setTextViewText(id("hc_widget_value"), CarGlucoseText.value(current.mgDl, unit))
                views.setTextColor(id("hc_widget_value"), color)
                val arrow = if (insight.isStale) "" else CarGlucoseText.arrow(insight.arrow)
                views.setTextViewText(id("hc_widget_arrow"), arrow)
                views.setTextColor(id("hc_widget_arrow"), color)
                val meta = if (insight.isStale) {
                    (if (fr) "Signal perdu · " else "Signal lost · ") + CarGlucoseText.ago(insight.ageMs)
                } else {
                    CarGlucoseText.unitLabel(unit) + " · " + CarGlucoseText.ago(insight.ageMs)
                }
                views.setTextViewText(id("hc_widget_meta"), meta)
            }
            // Smaller number for mmol/L ("12.4") so it fits the same cell.
            val size = if (CarGlucoseText.isMmol(unit)) 40f else 46f
            views.setTextViewTextSize(id("hc_widget_value"), TypedValue.COMPLEX_UNIT_SP, size)

            context.packageManager.getLaunchIntentForPackage(context.packageName)?.let { launch ->
                val pending = PendingIntent.getActivity(
                    context, 0, launch, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
                )
                views.setOnClickPendingIntent(id("hc_widget_root"), pending)
            }
            manager.updateAppWidget(ids, views)
        }
    }
}
