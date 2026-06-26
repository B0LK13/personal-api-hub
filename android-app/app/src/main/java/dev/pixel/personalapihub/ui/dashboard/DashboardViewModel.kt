package dev.pixel.personalapihub.ui.dashboard

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dev.pixel.personalapihub.data.api.HubApiProvider
import dev.pixel.personalapihub.data.model.Task
import dev.pixel.personalapihub.data.model.TaskSummary
import dev.pixel.personalapihub.data.model.WorkstationStatus
import dev.pixel.personalapihub.data.repository.SettingsRepository
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class DashboardViewModel(
    private val provider: HubApiProvider,
    private val settingsRepository: SettingsRepository
) : ViewModel() {

    private val hubApi get() = provider.api

    var uiState by mutableStateOf(DashboardUiState())
        private set

    var githubRepo by mutableStateOf("")
        private set

    init {
        load()
    }

    fun load() {
        viewModelScope.launch {
            uiState = uiState.copy(isLoading = true, error = null)
            try {
                githubRepo = settingsRepository.githubRepo.first()
                val status = hubApi.getStatus()
                val current = hubApi.getCurrentTasks()
                uiState = uiState.copy(
                    isLoading = false,
                    isOnline = status.ok,
                    status = status,
                    tasks = status.tasks,
                    items = current.items.filter { it.status != "Completed" },
                    error = if (!current.available) "Task database unavailable" else null
                )
            } catch (e: Exception) {
                uiState = uiState.copy(
                    isLoading = false,
                    isOnline = false,
                    error = e.message ?: "Unknown error"
                )
            }
        }
    }

    fun deleteTask(task: Task) {
        viewModelScope.launch {
            try {
                hubApi.deleteTask(task.id)
                load()
            } catch (e: Exception) {
                uiState = uiState.copy(error = e.message)
            }
        }
    }
}

data class DashboardUiState(
    val isLoading: Boolean = false,
    val isOnline: Boolean = false,
    val status: WorkstationStatus? = null,
    val tasks: TaskSummary = TaskSummary(),
    val items: List<Task> = emptyList(),
    val error: String? = null
)
