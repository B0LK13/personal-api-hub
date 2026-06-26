package dev.pixel.personalapihub.ui.components

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.DismissDirection
import androidx.compose.material.DismissValue
import androidx.compose.material.ExperimentalMaterialApi
import androidx.compose.material.SwipeToDismiss
import androidx.compose.material.rememberDismissState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import dev.pixel.personalapihub.data.model.Task
import dev.pixel.personalapihub.ui.theme.AccentBad
import dev.pixel.personalapihub.ui.theme.AccentInfo
import dev.pixel.personalapihub.ui.theme.AccentOk
import dev.pixel.personalapihub.ui.theme.AccentWarn
import dev.pixel.personalapihub.ui.theme.PanelBorder
import dev.pixel.personalapihub.ui.theme.SurfaceDark
import dev.pixel.personalapihub.ui.theme.TextMuted
import dev.pixel.personalapihub.ui.theme.TextPrimary
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit

/**
 * Wraps [TaskCard] with swipe gestures: swipe right to complete (recoverable via
 * Undo), swipe left to request deletion (confirmed by the caller before the hard
 * delete). The delete direction never auto-dismisses — [onRequestDelete] is fired
 * and the card snaps back so a confirmation dialog can decide.
 */
@OptIn(ExperimentalMaterialApi::class)
@Composable
fun SwipeableTaskCard(
    task: Task,
    githubRepo: String,
    onClick: () -> Unit,
    onComplete: () -> Unit,
    onRequestDelete: () -> Unit,
    modifier: Modifier = Modifier
) {
    val dismissState = rememberDismissState(
        confirmStateChange = { value ->
            when (value) {
                DismissValue.DismissedToEnd -> {
                    onComplete()
                    true
                }
                DismissValue.DismissedToStart -> {
                    onRequestDelete()
                    false
                }
                else -> false
            }
        }
    )
    SwipeToDismiss(
        state = dismissState,
        modifier = modifier,
        directions = setOf(DismissDirection.StartToEnd, DismissDirection.EndToStart),
        background = {
            val toComplete = dismissState.dismissDirection == DismissDirection.StartToEnd
            val color = if (toComplete) AccentOk else AccentBad
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .clip(RoundedCornerShape(16.dp))
                    .background(color.copy(alpha = 0.18f))
                    .padding(horizontal = 20.dp),
                contentAlignment = if (toComplete) Alignment.CenterStart else Alignment.CenterEnd
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (toComplete) {
                        Icon(Icons.Default.Check, contentDescription = null, tint = color)
                        Text("Complete", color = color, style = MaterialTheme.typography.labelLarge)
                    } else {
                        Text("Delete", color = color, style = MaterialTheme.typography.labelLarge)
                        Icon(Icons.Default.Delete, contentDescription = null, tint = color)
                    }
                }
            }
        },
        dismissContent = {
            TaskCard(
                task = task,
                githubRepo = githubRepo,
                modifier = Modifier.fillMaxWidth(),
                onClick = onClick
            )
        }
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TaskCard(
    task: Task,
    githubRepo: String,
    modifier: Modifier = Modifier,
    onClick: () -> Unit = {}
) {
    val context = LocalContext.current
    val statusColor = when {
        task.overdue -> AccentBad
        task.status == "In Progress" -> AccentInfo
        else -> Color.White.copy(alpha = 0.1f)
    }

    Card(
        onClick = onClick,
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = SurfaceDark),
        border = androidx.compose.foundation.BorderStroke(1.dp, PanelBorder)
    ) {
        Box(modifier = Modifier.fillMaxWidth()) {
            Box(
                modifier = Modifier
                    .align(Alignment.CenterStart)
                    .width(4.dp)
                    .height(60.dp)
                    .background(statusColor)
            )
            Column(modifier = Modifier.padding(16.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.Top
                ) {
                    Text(
                        text = task.name,
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary,
                        modifier = Modifier.weight(1f)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Badge(task.status, statusColor)
                        Badge(task.priority, priorityColor(task.priority))
                    }
                }
                Spacer(modifier = Modifier.height(8.dp))
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    task.category?.let { Meta("Category: $it") }
                    task.projectName?.let { Meta("Project: $it") }
                    Meta("Phase: ${task.phase}")
                    relativeDue(task.dueDate, task.overdue)?.let { Meta(it) }
                    task.githubIssue?.let { issue ->
                        IssueLink(
                            issue = issue,
                            githubRepo = githubRepo,
                            onOpen = { url ->
                                context.startActivity(
                                    Intent(Intent.ACTION_VIEW, Uri.parse(url))
                                )
                            }
                        )
                    }
                }
                if (task.tags.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        task.tags.forEach { tag ->
                            val tagColor = try {
                                Color(android.graphics.Color.parseColor(tag.color))
                            } catch (_: Exception) {
                                TextMuted
                            }
                            TagPill(tag.name, tagColor)
                        }
                    }
                }
                if (!task.note.isNullOrBlank()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = task.note,
                        style = MaterialTheme.typography.bodyMedium,
                        color = TextPrimary.copy(alpha = 0.92f),
                        maxLines = 3,
                        overflow = TextOverflow.Ellipsis
                    )
                }
                task.updatedAt?.let {
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = "Updated $it",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextMuted
                    )
                }
            }
        }
    }
}

@Composable
private fun Badge(text: String, color: Color) {
    Text(
        text = text,
        style = MaterialTheme.typography.labelSmall,
        color = color,
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(color.copy(alpha = 0.12f))
            .padding(horizontal = 10.dp, vertical = 4.dp)
    )
}

@Composable
private fun Meta(text: String) {
    Text(
        text = text,
        style = MaterialTheme.typography.bodyMedium,
        color = TextMuted
    )
}

@Composable
private fun IssueLink(issue: String, githubRepo: String, onOpen: (String) -> Unit) {
    val text = "Issue #$issue"
    val url = if (githubRepo.isNotBlank()) "https://github.com/$githubRepo/issues/$issue" else ""
    if (url.isNotBlank()) {
        Text(
            text = text,
            style = MaterialTheme.typography.bodyMedium,
            color = AccentInfo,
            modifier = Modifier.clickable { onOpen(url) }
        )
    } else {
        Meta(text)
    }
}

@Composable
private fun TagPill(name: String, color: Color) {
    Text(
        text = name,
        style = MaterialTheme.typography.labelSmall,
        color = color,
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(Color.White.copy(alpha = 0.06f))
            .padding(horizontal = 10.dp, vertical = 4.dp)
    )
}

private fun priorityColor(priority: String): Color = when (priority.lowercase()) {
    "high" -> AccentBad
    "medium" -> AccentWarn
    else -> Color.White.copy(alpha = 0.1f)
}

private fun relativeDue(dueDate: String?, overdue: Boolean): String? {
    if (dueDate.isNullOrBlank()) return null
    return try {
        val date = LocalDate.parse(dueDate.take(10))
        val today = LocalDate.now()
        val days = ChronoUnit.DAYS.between(today, date)
        when {
            overdue -> if (days == -1L) "1 day overdue" else "${kotlin.math.abs(days)} days overdue"
            days == 0L -> "Due today"
            days == 1L -> "Due tomorrow"
            days == -1L -> "Due yesterday"
            days > 0 -> "Due in $days days"
            else -> "Due ${days.formatDays()} ago"
        }
    } catch (_: Exception) {
        dueDate
    }
}

private fun Long.formatDays(): String = if (this == -1L) "1 day" else "${kotlin.math.abs(this)} days"
