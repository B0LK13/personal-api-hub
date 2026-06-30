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
            WidgetBody(
                openCount = openCount,
                nextDue = nextDue,
                securitySeverity = snapshot.securitySeverity,
                securityAlertCount = snapshot.securityAlertCount,
                onClick = launchApp
            )
        }
    }
}

@androidx.compose.runtime.Composable
private fun WidgetBody(
    openCount: Int,
    nextDue: Task?,
    securitySeverity: String,
    securityAlertCount: Int,
    onClick: Action
) {
    val severityColor = when (securitySeverity) {
        "critical" -> Color(0xFFEF4444)
        "warning" -> Color(0xFFF59E0B)
        else -> Color(0xFF22C55E)
    }
    val securityLabel = when {
        securityAlertCount > 0 -> "$securityAlertCount alert(s) — ${securitySeverity.uppercase()}"
        else -> "SECURE"
    }
    Column(
        modifier = GlanceModifier
            .fillMaxSize()
            .background(ColorProvider(Color(0xFF0E1116)))
            .padding(12.dp)
            .clickable(onClick),
        verticalAlignment = Alignment.Vertical.CenterVertically
    ) {
        Text(
            text = securityLabel,
            style = TextStyle(color = ColorProvider(severityColor), fontWeight = FontWeight.Bold, fontSize = 11.sp)
        )
        Text(
            text = "Open tasks",
            style = TextStyle(color = ColorProvider(Color(0xFF9AA4B2)), fontSize = 12.sp)
        )
        Text(
            text = openCount.toString(),
            style = TextStyle(
                color = ColorProvider(Color(0xFFE6EDF3)),
                fontWeight = FontWeight.Bold,
                fontSize = 26.sp
            )
        )
        Text(
            text = nextDue?.let { "Next: ${it.name}" } ?: "No upcoming tasks",
            style = TextStyle(color = ColorProvider(Color(0xFF9AA4B2)), fontSize = 11.sp),
            maxLines = 1
        )
    }
}

class HubWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = HubWidget()
}
