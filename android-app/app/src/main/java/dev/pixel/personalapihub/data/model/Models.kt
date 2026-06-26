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
data class WorkstationStatus(
    val ok: Boolean,
    val time: String? = null,
    val config: Config = Config(),
    val tasks: TaskSummary = TaskSummary(),
    @SerialName("current_tasks") val currentTasks: TaskListResponse = TaskListResponse(false)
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
