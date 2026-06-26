package dev.pixel.personalapihub.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import dev.pixel.personalapihub.data.model.TaskSummary
import dev.pixel.personalapihub.ui.theme.AccentBad
import dev.pixel.personalapihub.ui.theme.AccentInfo
import dev.pixel.personalapihub.ui.theme.AccentOk
import dev.pixel.personalapihub.ui.theme.AccentWarn
import dev.pixel.personalapihub.ui.theme.PanelBorder
import dev.pixel.personalapihub.ui.theme.SurfaceDark
import dev.pixel.personalapihub.ui.theme.TextMuted
import dev.pixel.personalapihub.ui.theme.TextPrimary

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun StatusHero(
    isOnline: Boolean,
    summary: TaskSummary,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(SurfaceDark)
            .padding(20.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                modifier = Modifier
                    .size(14.dp)
                    .clip(CircleShape)
                    .background(if (isOnline) AccentOk else AccentBad)
            )
            Text(
                text = if (isOnline) "Online" else "Offline",
                style = MaterialTheme.typography.headlineSmall,
                color = TextPrimary,
                modifier = Modifier.padding(start = 12.dp)
            )
        }
        Spacer(modifier = Modifier.size(16.dp))
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Pill("Open", summary.openTotal.toString())
            Pill("Due today", summary.dueToday.toString())
            Pill("Overdue", summary.overdue.toString())
            Pill("In progress", (summary.counts["In Progress"] ?: 0).toString())
        }
    }
}

@Composable
private fun Pill(label: String, value: String) {
    Row(
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(Color.White.copy(alpha = 0.05f))
            .padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = "$label ",
            style = MaterialTheme.typography.bodyMedium,
            color = TextMuted
        )
        Text(
            text = value,
            style = MaterialTheme.typography.titleMedium,
            color = TextPrimary
        )
    }
}
