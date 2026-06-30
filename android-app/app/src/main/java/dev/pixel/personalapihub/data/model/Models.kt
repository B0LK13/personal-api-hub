package dev.pixel.personalapihub.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class Task(
    val id: Int,
    val name: String,
    val status: String,
    val priority: String,
    val category: String? = null,
    val phase: Int = 0,
    @SerialName("due_date") val dueDate: String? = null,
    val overdue: Boolean = false,
    @SerialName("updated_at") val updatedAt: String? = null,
    val note: String? = null,
    @SerialName("notes_full") val notesFull: String? = null,
    @SerialName("github_issue") val githubIssue: String? = null,
    @SerialName("project_name") val projectName: String? = null,
    val tags: List<Tag> = emptyList()
)

@Serializable
data class Tag(
    val name: String,
    val color: String
)

@Serializable
data class TaskListResponse(
    val available: Boolean,
    val items: List<Task> = emptyList()
)

@Serializable
data class TaskSummary(
    val available: Boolean = true,
    @SerialName("open_total") val openTotal: Int = 0,
    @SerialName("due_today") val dueToday: Int = 0,
    val overdue: Int = 0,
    val counts: Map<String, Int> = emptyMap()
)

@Serializable
data class Config(
    @SerialName("github_repo") val githubRepo: String = ""
)

@Serializable
data class MemoryInfo(
    @SerialName("used_mb") val usedMb: Int? = null,
    @SerialName("total_mb") val totalMb: Int? = null,
    @SerialName("available_mb") val availableMb: Int? = null
)

@Serializable
data class DiskInfo(
    @SerialName("total_gb") val totalGb: Double = 0.0,
    @SerialName("used_gb") val usedGb: Double = 0.0,
    @SerialName("free_gb") val freeGb: Double = 0.0,
    @SerialName("used_percent") val usedPercent: Int = 0
)

@Serializable
data class DeviceStatus(
    val memory: MemoryInfo = MemoryInfo(),
    val disk: DiskInfo = DiskInfo()
)

@Serializable
data class RuntimeInfo(
    @SerialName("tmux_sessions") val tmuxSessions: List<String> = emptyList(),
    @SerialName("ollama_running") val ollamaRunning: Boolean = false,
    @SerialName("syncthing_running") val syncthingRunning: Boolean = false,
    @SerialName("agent_monitor_running") val agentMonitorRunning: Boolean = false,
    @SerialName("active_ports") val activePorts: List<String> = emptyList()
)

@Serializable
data class AndroidStatus(
    val available: Boolean = false,
    val devices: List<String> = emptyList(),
    val tunnels: List<String> = emptyList()
)

@Serializable
data class AiStatus(
    val available: Boolean = false,
    val running: Boolean = false,
    val models: List<String> = emptyList()
)

@Serializable
data class WorkstationStatus(
    val ok: Boolean,
    val time: String? = null,
    val config: Config = Config(),
    val device: DeviceStatus = DeviceStatus(),
    val runtime: RuntimeInfo = RuntimeInfo(),
    val android: AndroidStatus = AndroidStatus(),
    val ai: AiStatus = AiStatus(),
    val tasks: TaskSummary = TaskSummary(),
    @SerialName("current_tasks") val currentTasks: TaskListResponse = TaskListResponse(false)
)

@Serializable
data class PortEntry(
    val port: String,
    val listening: Boolean,
    val listeners: List<String> = emptyList()
)

@Serializable
data class PortResponse(
    val available: Boolean,
    val ports: List<PortEntry> = emptyList()
)

@Serializable
data class AuditFailure(
    val ts: String,
    val command: String,
    @SerialName("exit_code") val exitCode: Int
)

@Serializable
data class AuditFailuresResponse(
    @SerialName("db_path") val dbPath: String? = null,
    val available: Boolean,
    val failures: List<AuditFailure> = emptyList()
)

@Serializable
data class MotdSummary(
    @SerialName("audit_failures_count") val auditFailuresCount: Int = 0,
    @SerialName("active_ports_count") val activePortsCount: Int = 0,
    @SerialName("adb_devices_connected") val adbDevicesConnected: Int = 0,
    @SerialName("ollama_running") val ollamaRunning: Boolean = false
)

@Serializable
data class MotdResponse(
    val ok: Boolean = false,
    val timestamp: String = "",
    val status: String = "ok",
    @SerialName("motd_message") val motdMessage: String = "",
    val summary: MotdSummary = MotdSummary(),
    @SerialName("recent_failures") val recentFailures: List<AuditFailure> = emptyList()
)

@Serializable
data class SecurityAlert(
    val level: String = "ok",
    val code: String = "",
    val message: String = ""
)

@Serializable
data class SecurityAuditSummary(
    @SerialName("audit_failures_count") val auditFailuresCount: Int = 0,
    @SerialName("disk_used_pct") val diskUsedPct: Double = 0.0,
    @SerialName("mem_used_pct") val memUsedPct: Double = 0.0,
    @SerialName("adb_devices") val adbDevices: Int = 0,
    @SerialName("active_ports") val activePorts: Int = 0
)

@Serializable
data class SecurityAuditResponse(
    val ok: Boolean = false,
    val timestamp: String = "",
    val severity: String = "ok",
    val alerts: List<SecurityAlert> = emptyList(),
    val summary: SecurityAuditSummary = SecurityAuditSummary(),
    @SerialName("recent_failures") val recentFailures: List<AuditFailure> = emptyList()
)

@Serializable
data class TaskPatch(
    val name: String? = null,
    val status: String? = null,
    val priority: String? = null,
    val category: String? = null,
    val phase: Int? = null,
    @SerialName("due_date") val dueDate: String? = null,
    @SerialName("github_issue") val githubIssue: String? = null,
    val notes: String? = null
)

@Serializable
data class TaskResponse(
    val ok: Boolean,
    val item: Task? = null,
    val error: String? = null
)

@Serializable
data class EnrichmentPreview(
    val available: Boolean,
    val proposals: List<EnrichmentProposal> = emptyList()
)

@Serializable
data class EnrichmentProposal(
    val id: Int,
    val name: String,
    val changes: Map<String, String?>
)

@Serializable
data class EnrichmentResult(
    val ok: Boolean,
    val updated: Int = 0,
    val error: String? = null
)
