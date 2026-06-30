package dev.pixel.personalapihub.ui.brief

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import dev.pixel.personalapihub.data.api.HubApi
import dev.pixel.personalapihub.data.repository.GenAiRepository
import dev.pixel.personalapihub.data.repository.SettingsRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

sealed interface BriefUiState {
    object Loading : BriefUiState
    data class Success(val content: String) : BriefUiState
    data class Error(val message: String) : BriefUiState
}

class MorningBriefViewModel(application: Application) : AndroidViewModel(application) {

    private val settingsRepo = SettingsRepository(application)
    private val aiRepo = GenAiRepository(application)

    private val _uiState = MutableStateFlow<BriefUiState>(BriefUiState.Loading)
    val uiState: StateFlow<BriefUiState> = _uiState

    init {
        loadBrief()
    }

    fun loadBrief() {
        viewModelScope.launch {
            _uiState.value = BriefUiState.Loading
            try {
                val url = settingsRepo.serverUrl.first()
                val apiKey = settingsRepo.apiKey.first()
                val api = HubApi(url, apiKey)

                val tasksResponse = api.getCurrentTasks()
                val failuresResponse = runCatching { api.getAuditFailures() }.getOrNull()

                val briefText = aiRepo.generateMorningBrief(
                    tasks = tasksResponse.items,
                    recentFailures = failuresResponse?.failures ?: emptyList()
                )
                _uiState.value = BriefUiState.Success(briefText)
            } catch (e: Exception) {
                _uiState.value = BriefUiState.Error(e.message ?: "Failed to generate brief")
            }
        }
    }
}
