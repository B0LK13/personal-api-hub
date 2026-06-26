package dev.pixel.personalapihub.ui.settings

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dev.pixel.personalapihub.data.api.HubApi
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
            val key = settingsRepository.apiKey.first()
            uiState = uiState.copy(
                serverUrl = url,
                githubRepo = repo,
                apiKey = key,
                isLoading = false
            )
        }
    }

    fun updateServerUrl(value: String) {
        uiState = uiState.copy(serverUrl = value, testResult = null)
    }
    fun updateGithubRepo(value: String) { uiState = uiState.copy(githubRepo = value) }
    fun updateApiKey(value: String) {
        uiState = uiState.copy(apiKey = value, testResult = null)
    }

    /** Ping GET /status against the entered URL/key without persisting them. */
    fun testConnection() {
        viewModelScope.launch {
            uiState = uiState.copy(testing = true, testResult = null)
            val result = try {
                val api = HubApi(uiState.serverUrl.trim(), uiState.apiKey.trim())
                val start = System.currentTimeMillis()
                val status = api.getStatus()
                val elapsed = System.currentTimeMillis() - start
                ConnectionTestResult(ok = status.ok, latencyMs = elapsed)
            } catch (e: Exception) {
                ConnectionTestResult(ok = false, message = e.message ?: "Unreachable")
            }
            uiState = uiState.copy(testing = false, testResult = result)
        }
    }

    fun save(onSaved: () -> Unit) {
        viewModelScope.launch {
            settingsRepository.setServerUrl(uiState.serverUrl.trim())
            settingsRepository.setGithubRepo(uiState.githubRepo.trim())
            settingsRepository.setApiKey(uiState.apiKey.trim())
            onSaved()
        }
    }
}

data class ConnectionTestResult(
    val ok: Boolean,
    val latencyMs: Long? = null,
    val message: String? = null
)

data class SettingsUiState(
    val isLoading: Boolean = true,
    val serverUrl: String = "",
    val githubRepo: String = "",
    val apiKey: String = "",
    val testing: Boolean = false,
    val testResult: ConnectionTestResult? = null,
    val error: String? = null
)
