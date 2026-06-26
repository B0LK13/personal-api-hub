package dev.pixel.personalapihub.ui.settings

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dev.pixel.personalapihub.data.repository.SettingsRepository
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class SettingsViewModel(private val settingsRepository: SettingsRepository) : ViewModel() {

    var uiState by mutableStateOf(SettingsUiState())
        private set

    init {
        viewModelScope.launch {
            val url = settingsRepository.serverUrl.first()
            val repo = settingsRepository.githubRepo.first()
            uiState = uiState.copy(serverUrl = url, githubRepo = repo, isLoading = false)
        }
    }

    fun updateServerUrl(value: String) { uiState = uiState.copy(serverUrl = value) }
    fun updateGithubRepo(value: String) { uiState = uiState.copy(githubRepo = value) }

    fun save(onSaved: () -> Unit) {
        viewModelScope.launch {
            settingsRepository.setServerUrl(uiState.serverUrl.trim())
            settingsRepository.setGithubRepo(uiState.githubRepo.trim())
            onSaved()
        }
    }
}

data class SettingsUiState(
    val isLoading: Boolean = true,
    val serverUrl: String = "",
    val githubRepo: String = "",
    val error: String? = null
)
