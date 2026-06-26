package dev.pixel.personalapihub.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import dev.pixel.personalapihub.R
import dev.pixel.personalapihub.data.model.AuditFailuresResponse
import dev.pixel.personalapihub.data.model.DeviceStatus
import dev.pixel.personalapihub.data.model.PortResponse
import dev.pixel.personalapihub.data.model.RuntimeInfo
import dev.pixel.personalapihub.data.model.TaskSummary
import dev.pixel.personalapihub.ui.theme.AccentBad
import dev.pixel.personalapihub.ui.theme.AccentInfo
import dev.pixel.personalapihub.ui.theme.AccentOk
import dev.pixel.personalapihub.ui.theme.AccentWarn
import dev.pixel.personalapihub.ui.theme.PanelBorder
import dev.pixel.personalapihub.ui.theme.SurfaceDark
import dev.pixel.personalapihub.ui.theme.TextMuted
import dev.pixel.personalapihub.ui.theme.TextPrimary

@Composable
fun PanelCard(
    title: String,
    badge: @Composable (() -> Unit)? = null,
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(SurfaceDark)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                color = TextPrimary
            )
            badge?.invoke()
        }
        content()
    }
}

@Composable
private fun RowValue(label: String, value: String, status: @Composable (() -> Unit)? = null) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(text = label, color = TextMuted, style = MaterialTheme.typography.bodyMedium)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(text = value, color = TextPrimary, style = MaterialTheme.typography.bodyMedium)
            status?.invoke()
        }
    }
}

@Composable
fun SystemPanel(device: DeviceStatus, runtime: RuntimeInfo) {
    val memory = device.memory
    val disk = device.disk
    val diskTone = when {
        disk.usedPercent >= 90 -> AccentBad
        disk.usedPercent >= 75 -> AccentWarn
        else -> AccentOk
    }
    PanelCard(title = stringResource(R.string.system), badge = { StatusBadge(text = stringResource(R.string.online), color = AccentOk) }) {
        RowValue(
            label = stringResource(R.string.memory),
            value = "${memory.usedMb?.toString() ?: "--"} MB used of ${memory.totalMb?.toString() ?: "--"} MB"
        )
        RowValue(
            label = stringResource(R.string.disk),
            value = "${disk.usedPercent}% used, ${disk.freeGb} GB free",
            status = { StatusBadge(text = if (disk.usedPercent >= 90) "Full" else if (disk.usedPercent >= 75) "Watch" else "OK", color = diskTone) }
        )
        RowValue(
            label = stringResource(R.string.tmux),
            value = "${runtime.tmuxSessions.size} sessions",
            status = { StatusBadge(text = if (runtime.tmuxSessions.isNotEmpty()) "Active" else "None", color = if (runtime.tmuxSessions.isNotEmpty()) AccentInfo else TextMuted.copy(alpha = 0.4f)) }
        )
        RowValue(
            label = stringResource(R.string.syncthing),
            value = if (runtime.syncthingRunning) "Running" else "Stopped",
            status = { StatusBadge(text = if (runtime.syncthingRunning) "On" else "Off", color = if (runtime.syncthingRunning) AccentOk else TextMuted.copy(alpha = 0.4f)) }
        )
        RowValue(
            label = stringResource(R.string.agent_monitor),
            value = if (runtime.agentMonitorRunning) "Running" else "Stopped",
            status = { StatusBadge(text = if (runtime.agentMonitorRunning) "On" else "Off", color = if (runtime.agentMonitorRunning) AccentOk else TextMuted.copy(alpha = 0.4f)) }
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PortsPanel(ports: PortResponse) {
    val liveCount = ports.ports.count { it.listening }
    PanelCard(
        title = stringResource(R.string.ports),
        badge = { StatusBadge(text = if (ports.available) "$liveCount live" else "Unavailable", color = if (ports.available) (if (liveCount > 0) AccentOk else TextMuted.copy(alpha = 0.4f)) else AccentBad) }
    ) {
        if (!ports.available) {
            Text(text = "Port scanner unavailable.", color = TextMuted, style = MaterialTheme.typography.bodyMedium)
        } else if (ports.ports.isEmpty()) {
            Text(text = stringResource(R.string.no_ports), color = TextMuted, style = MaterialTheme.typography.bodyMedium)
        } else {
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                ports.ports.forEach { port ->
                    PortChip(port = port.port, listening = port.listening)
                }
            }
        }
    }
}

@Composable
private fun PortChip(port: String, listening: Boolean) {
    Column(
        modifier = Modifier
            .clip(RoundedCornerShape(12.dp))
            .background(if (listening) AccentOk.copy(alpha = 0.12f) else TextMuted.copy(alpha = 0.08f))
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp)
    ) {
        Text(text = port, color = TextPrimary, style = MaterialTheme.typography.bodyMedium)
        Text(text = if (listening) "Listening" else "Idle", color = TextMuted, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun AndroidPanel(android: dev.pixel.personalapihub.data.model.AndroidStatus) {
    PanelCard(
        title = stringResource(R.string.android),
        badge = { StatusBadge(text = if (android.available) (if (android.devices.isNotEmpty()) "Device" else "Ready") else "Missing", color = if (android.available) (if (android.devices.isNotEmpty()) AccentOk else TextMuted.copy(alpha = 0.4f)) else AccentBad) }
    ) {
        RowValue(
            label = stringResource(R.string.adb),
            value = if (android.available) "Available" else "Not installed",
            status = { StatusBadge(text = if (android.available) "OK" else "Missing", color = if (android.available) AccentOk else AccentBad) }
        )
        RowValue(label = stringResource(R.string.devices), value = if (android.devices.isNotEmpty()) android.devices.joinToString(", ") else "None")
        RowValue(label = stringResource(R.string.reverse_tunnels), value = if (android.tunnels.isNotEmpty()) android.tunnels.joinToString(" | ") else "None")
    }
}

@Composable
fun TaskSummaryPanel(summary: TaskSummary) {
    val open = summary.openTotal
    PanelCard(
        title = stringResource(R.string.task_summary),
        badge = { StatusBadge(text = if (summary.overdue > 0) "${summary.overdue} late" else "$open open", color = if (summary.overdue > 0) AccentBad else AccentOk) }
    ) {
        RowValue(label = stringResource(R.string.todo), value = (summary.counts["Todo"] ?: 0).toString())
        RowValue(label = stringResource(R.string.in_progress), value = (summary.counts["In Progress"] ?: 0).toString())
        RowValue(label = stringResource(R.string.completed), value = (summary.counts["Completed"] ?: 0).toString())
        RowValue(
            label = stringResource(R.string.due_today),
            value = summary.dueToday.toString(),
            status = { StatusBadge(text = if (summary.dueToday > 0) "Due" else "Clear", color = if (summary.dueToday > 0) AccentInfo else AccentOk) }
        )
        RowValue(
            label = stringResource(R.string.overdue),
            value = summary.overdue.toString(),
            status = { StatusBadge(text = if (summary.overdue > 0) "Late" else "Clear", color = if (summary.overdue > 0) AccentBad else AccentOk) }
        )
    }
}

@Composable
fun EnrichmentPanel(
    enrichment: dev.pixel.personalapihub.data.model.EnrichmentPreview,
    onPreview: () -> Unit,
    onApply: () -> Unit
) {
    val proposals = enrichment.proposals
    PanelCard(
        title = stringResource(R.string.enrichment),
        badge = { StatusBadge(text = if (enrichment.available) "${proposals.size} pending" else "No DB", color = if (enrichment.available) (if (proposals.isNotEmpty()) AccentWarn else AccentOk) else AccentBad) }
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = onPreview) { Text(text = stringResource(R.string.preview)) }
            Button(onClick = onApply) { Text(text = stringResource(R.string.apply_all)) }
        }
        if (!enrichment.available) {
            Text(text = "Task database unavailable.", color = TextMuted, style = MaterialTheme.typography.bodyMedium)
        } else if (proposals.isEmpty()) {
            Text(text = stringResource(R.string.no_suggestions), color = TextMuted, style = MaterialTheme.typography.bodyMedium)
        } else {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                proposals.forEach { proposal ->
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(TextMuted.copy(alpha = 0.08f))
                            .padding(10.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        Text(text = proposal.name, color = TextPrimary, style = MaterialTheme.typography.bodyMedium)
                        Text(
                            text = proposal.changes.entries.joinToString(", ") { "${it.key} → ${it.value}" },
                            color = TextMuted,
                            style = MaterialTheme.typography.bodySmall
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun AuditFailuresPanel(audit: AuditFailuresResponse) {
    val failures = audit.failures
    PanelCard(
        title = stringResource(R.string.recent_failures),
        badge = { StatusBadge(text = if (audit.available) "${failures.size} recent" else "No DB", color = if (audit.available) (if (failures.isNotEmpty()) AccentWarn else AccentOk) else AccentBad) }
    ) {
        if (!audit.available) {
            Text(text = "${audit.dbPath ?: "Audit database"} unavailable.", color = TextMuted, style = MaterialTheme.typography.bodyMedium)
        } else if (failures.isEmpty()) {
            Text(text = stringResource(R.string.no_failures), color = TextMuted, style = MaterialTheme.typography.bodyMedium)
        } else {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                failures.forEach { failure ->
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(TextMuted.copy(alpha = 0.08f))
                            .padding(10.dp),
                        verticalArrangement = Arrangement.spacedBy(2.dp)
                    ) {
                        Text(text = failure.command, color = TextPrimary, style = MaterialTheme.typography.bodyMedium)
                        Text(text = "exit ${failure.exitCode} - ${failure.ts}", color = TextMuted, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun OverviewMetrics(
    isOnline: Boolean,
    tasks: TaskSummary,
    ports: PortResponse,
    ai: dev.pixel.personalapihub.data.model.AiStatus,
    modifier: Modifier = Modifier
) {
    val livePorts = ports.ports.count { it.listening }
    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(
            text = stringResource(R.string.overview),
            style = MaterialTheme.typography.titleMedium,
            color = TextPrimary
        )
        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            maxItemsInEachRow = 2
        ) {
            MetricCard(
                label = stringResource(R.string.health),
                value = if (isOnline) "Online" else "Offline",
                detail = if (isOnline) "Live API" else "Unreachable",
                modifier = Modifier.weight(1f)
            )
            MetricCard(
                label = stringResource(R.string.open_tasks),
                value = if (tasks.available) tasks.openTotal.toString() else "No DB",
                detail = if (tasks.available) "${tasks.dueToday} due today, ${tasks.overdue} overdue" else "Task database unavailable",
                modifier = Modifier.weight(1f)
            )
            MetricCard(
                label = stringResource(R.string.ports),
                value = if (ports.available) livePorts.toString() else "No scan",
                detail = if (ports.available) "${ports.ports.size} tracked ports" else "Port scanner unavailable",
                modifier = Modifier.weight(1f)
            )
            MetricCard(
                label = stringResource(R.string.models),
                value = if (ai.available) ai.models.size.toString() else "No Ollama",
                detail = if (ai.available) (if (ai.running) "Ollama running" else "Ollama installed") else "Ollama unavailable",
                modifier = Modifier.weight(1f)
            )
        }
    }
}

@Composable
private fun MetricCard(label: String, value: String, detail: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(16.dp))
            .background(SurfaceDark)
            .border(1.dp, PanelBorder, RoundedCornerShape(16.dp))
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text(text = label, style = MaterialTheme.typography.labelSmall, color = TextMuted)
        Text(text = value, style = MaterialTheme.typography.headlineMedium, color = TextPrimary)
        Text(text = detail, style = MaterialTheme.typography.bodySmall, color = TextMuted)
    }
}

@Composable
fun StatusBadge(text: String, color: androidx.compose.ui.graphics.Color) {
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
