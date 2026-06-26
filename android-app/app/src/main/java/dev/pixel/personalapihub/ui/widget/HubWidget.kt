package dev.pixel.personalapihub.ui.widget

import android.content.Context
import android.content.Intent
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.action.Action
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.provideContent
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Column
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.padding
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import dev.pixel.personalapihub.MainActivity
import dev.pixel.personalapihub.data.local.CacheStore
import dev.pixel.personalapihub.data.model.Task

class HubWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val snapshot = CacheStore(context).load()
        val openCount = snapshot.summary?.openTotal ?: snapshot.items.size
        val nextDue = snapshot.items
            .filter { !it.dueDate.isNullOrBlank() }
            .minByOrNull { it.dueDate!! }

        val launchApp = actionStartActivity(Intent(context, MainActivity::class.java))
        provideContent {
            WidgetBody(openCount, nextDue, launchApp)
        }
    }
}

@androidx.compose.runtime.Composable
private fun WidgetBody(openCount: Int, nextDue: Task?, onClick: Action) {
    Column(
        modifier = GlanceModifier
            .fillMaxSize()
            .background(ColorProvider(Color(0xFF0E1116)))
            .padding(12.dp)
            .clickable(onClick),
        verticalAlignment = Alignment.Vertical.CenterVertically
    ) {
        Text(
            text = "Open tasks",
            style = TextStyle(color = ColorProvider(Color(0xFF9AA4B2)), fontSize = 12.sp)
        )
        Text(
            text = openCount.toString(),
            style = TextStyle(
                color = ColorProvider(Color(0xFFE6EDF3)),
                fontWeight = FontWeight.Bold,
                fontSize = 28.sp
            )
        )
        Text(
            text = nextDue?.let { "Next: ${it.name}" } ?: "Nothing due",
            style = TextStyle(color = ColorProvider(Color(0xFF9AA4B2)), fontSize = 12.sp),
            maxLines = 1
        )
    }
}

class HubWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = HubWidget()
}
