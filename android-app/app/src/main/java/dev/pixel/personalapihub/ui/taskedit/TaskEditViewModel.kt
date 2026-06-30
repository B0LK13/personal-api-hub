package dev.pixel.personalapihub.ui.taskedit

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dev.pixel.personalapihub.data.api.HubApiProvider
import dev.pixel.personalapihub.data.model.Task
import dev.pixel.personalapihub.data.model.TaskPatch
import kotlinx.coroutines.launch

class TaskEditViewModel(private val provider: HubApiProvider) : ViewModel() {

    private val hubApi get() = provider.api

    var uiState by mutableStateOf(TaskEditUiState())
        private set

    fun load(taskId: Int) {
        viewModelScope.launch {
            uiState = uiState.copy(isLoading = true, error = null)
            try {
                val response = hubApi.getTask(taskId)
                response.item?.let { task ->
                    uiState = uiState.copy(
                        isLoading = false,
                        task = task,
                        name = task.name,
                        status = task.status,
                        priority = task.priority,
                        category = task.category ?: "",
                        phase = task.phase.toString(),
                        dueDate = task.dueDate ?: "",
                        githubIssue = task.githubIssue ?: "",
                        notes = task.notesFull ?: task.note ?: ""
                    )
                } ?: run {
                    uiState = uiState.copy(isLoading = false, error = response.error ?: "Task not found")
                }
            } catch (e: Exception) {
                uiState = uiState.copy(isLoading = false, error = e.message)
            }
        }
    }

    fun updateName(value: String) { uiState = uiState.copy(name = value) }
    fun updateStatus(value: String) { uiState = uiState.copy(status = value) }
    fun updatePriority(value: String) { uiState = uiState.copy(priority = value) }
    fun updateCategory(value: String) { uiState = uiState.copy(category = value) }
    fun updatePhase(value: String) { uiState = uiState.copy(phase = value) }
    fun updateDueDate(value: String) { uiState = uiState.copy(dueDate = value) }
    fun updateGithubIssue(value: String) { uiState = uiState.copy(githubIssue = value) }
    fun updateNotes(value: String) { uiState = uiState.copy(notes = value) }

    fun save(taskId: Int?, onSaved: () -> Unit) {
        viewModelScope.launch {
            uiState = uiState.copy(isSaving = true, error = null)
            try {
                val patch = TaskPatch(
                    name = uiState.name.trim().takeIf { it.isNotBlank() },
                    status = uiState.status.takeIf { it.isNotBlank() },
                    priority = uiState.priority.takeIf { it.isNotBlank() },
                    category = uiState.category.trim().takeIf { it.isNotBlank() },
                    phase = uiState.phase.toIntOrNull(),
                    dueDate = uiState.dueDate.trim().takeIf { it.isNotBlank() },
                    githubIssue = uiState.githubIssue.trim().takeIf { it.isNotBlank() },
                    notes = uiState.notes.trim().takeIf { it.isNotBlank() }
                )
                if (taskId == null) {
                    hubApi.createTask(patch.copy(name = uiState.name.trim()))
                } else {
                    hubApi.updateTask(taskId, patch)
                }
                onSaved()
            } catch (e: Exception) {
                uiState = uiState.copy(isSaving = false, error = e.message)
            }
        }
    }

    fun proofreadNotes(context: android.content.Context) {
        viewModelScope.launch {
            if (uiState.notes.isNotBlank()) {
                val repo = dev.pixel.personalapihub.data.repository.GenAiRepository(context)
                val proofread = repo.proofreadNote(uiState.notes)
                uiState = uiState.copy(notes = proofread)
            }
        }
    }

    fun delete(taskId: Int, onDeleted: () -> Unit) {
        viewModelScope.launch {
            uiState = uiState.copy(isSaving = true, error = null)
            try {
                hubApi.deleteTask(taskId)
                onDeleted()
            } catch (e: Exception) {
                uiState = uiState.copy(isSaving = false, error = e.message)
            }
        }
    }
}

data class TaskEditUiState(
    val isLoading: Boolean = false,
    val isSaving: Boolean = false,
    val task: Task? = null,
    val name: String = "",
    val status: String = "Todo",
    val priority: String = "medium",
    val category: String = "",
    val phase: String = "0",
    val dueDate: String = "",
    val githubIssue: String = "",
    val notes: String = "",
    val error: String? = null
)
