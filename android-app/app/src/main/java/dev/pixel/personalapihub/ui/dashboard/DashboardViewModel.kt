package dev.pixel.personalapihub.ui.dashboard

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dev.pixel.personalapihub.data.api.HubApiProvider
import dev.pixel.personalapihub.data.local.CacheStore
import dev.pixel.personalapihub.data.model.AuditFailuresResponse
import dev.pixel.personalapihub.data.model.EnrichmentPreview
import dev.pixel.personalapihub.data.model.PortResponse
import dev.pixel.personalapihub.data.model.Task
import dev.pixel.personalapihub.data.model.TaskPatch
import dev.pixel.personalapihub.data.model.TaskSummary
import dev.pixel.personalapihub.data.model.WorkstationStatus
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class DashboardViewModel(
    private val provider: HubApiProvider,
    private val cache: CacheStore? = null
) : ViewModel() {

    private val hubApi get() = provider.api

    var uiState by mutableStateOf(DashboardUiState())
        private set

    var githubRepo by mutableStateOf("")
        private set

    var query by mutableStateOf("")
        private set

    var statusFilter by mutableStateOf<String?>(null)
        private set

    /** Open tasks after applying the search query and status filter. */
    val visibleItems: List<Task>
        get() = uiState.items.filter { task ->
            (statusFilter == null || task.status == statusFilter) &&
                (query.isBlank() ||
                    task.name.contains(query, ignoreCase = true) ||
                    task.category?.contains(query, ignoreCase = true) == true ||
                    task.projectName?.contains(query, ignoreCase = true) == true)
        }

    fun updateQuery(value: String) { query = value }

    fun updateStatusFilter(value: String?) { statusFilter = value }

    init {
        // The embedded Python server can take a few seconds to bind on a cold
        // start, so retry the very first load before falling back to offline.
        load(retries = 4)
    }

    fun load(retries: Int = 0) {
        viewModelScope.launch {
            uiState = uiState.copy(isLoading = true, error = null)
            var attempt = 0
            while (true) {
                try {
                    val status = hubApi.getStatus()
                    githubRepo = status.config.githubRepo
                    val ports = hubApi.getPorts()
                    val audit = hubApi.getAuditFailures()
                    val enrichment = hubApi.enrichmentPreview()
                    uiState = uiState.copy(
                        isLoading = false,
                        isOnline = status.ok,
                        isStale = false,
                        status = status,
                        tasks = status.tasks,
                        items = status.currentTasks.items,
                        ports = ports,
                        auditFailures = audit,
                        enrichment = enrichment,
                        lastUpdated = status.time,
                        error = if (!status.currentTasks.available) "Task database unavailable" else null
                    )
                    if (status.currentTasks.available) {
                        cache?.save(status.currentTasks.items, status.tasks, status.time)
                    }
                    return@launch
                } catch (e: Exception) {
                    if (attempt < retries) {
                        attempt++
                        delay(1500)
                        continue
                    }
                    handleLoadFailure(e)
                    return@launch
                }
            }
        }
    }

    private suspend fun handleLoadFailure(e: Exception) {
        val snapshot = cache?.load()
        if (snapshot != null && snapshot.items.isNotEmpty()) {
            uiState = uiState.copy(
                isLoading = false,
                isOnline = false,
                isStale = true,
                items = snapshot.items,
                tasks = snapshot.summary ?: uiState.tasks,
                lastUpdated = snapshot.updatedAt,
                error = null
            )
        } else {
            uiState = uiState.copy(
                isLoading = false,
                isOnline = false,
                error = e.message ?: "Unknown error"
            )
        }
    }

    fun applyEnrichment(onDone: () -> Unit = {}) {
        viewModelScope.launch {
            try {
                hubApi.enrichmentApply()
                load()
            } catch (e: Exception) {
                uiState = uiState.copy(error = e.message)
            } finally {
                onDone()
            }
        }
    }

    /** Mark a task complete, optimistically dropping it from the open list. */
    fun completeTask(task: Task) {
        viewModelScope.launch {
            uiState = uiState.copy(items = uiState.items.filterNot { it.id == task.id })
            try {
                hubApi.updateTask(task.id, TaskPatch(status = "Completed"))
                load()
            } catch (e: Exception) {
                uiState = uiState.copy(error = e.message)
                load()
            }
        }
    }

    /** Undo a completion by restoring the task's previous status. */
    fun reopenTask(task: Task) {
        viewModelScope.launch {
            try {
                val original = task.status.takeIf { it.isNotBlank() && it != "Completed" } ?: "Todo"
                hubApi.updateTask(task.id, TaskPatch(status = original))
                load()
            } catch (e: Exception) {
                uiState = uiState.copy(error = e.message)
            }
        }
    }

    fun deleteTask(task: Task) {
        viewModelScope.launch {
            uiState = uiState.copy(items = uiState.items.filterNot { it.id == task.id })
            try {
                hubApi.deleteTask(task.id)
                load()
            } catch (e: Exception) {
                uiState = uiState.copy(error = e.message)
                load()
            }
        }
    }
}

data class DashboardUiState(
    val isLoading: Boolean = false,
    val isOnline: Boolean = false,
    val isStale: Boolean = false,
    val status: WorkstationStatus? = null,
    val tasks: TaskSummary = TaskSummary(),
    val items: List<Task> = emptyList(),
    val ports: PortResponse = PortResponse(false),
    val auditFailures: AuditFailuresResponse = AuditFailuresResponse(available = false),
    val enrichment: EnrichmentPreview = EnrichmentPreview(false),
    val lastUpdated: String? = null,
    val error: String? = null
)
