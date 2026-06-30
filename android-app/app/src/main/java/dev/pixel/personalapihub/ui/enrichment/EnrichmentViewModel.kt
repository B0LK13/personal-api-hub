package dev.pixel.personalapihub.ui.enrichment

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import dev.pixel.personalapihub.data.api.HubApi
import dev.pixel.personalapihub.data.model.EnrichmentProposal
import dev.pixel.personalapihub.data.repository.SettingsRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

sealed interface EnrichmentUiState {
    object Loading : EnrichmentUiState
    data class Success(val proposals: List<EnrichmentProposal>, val appliedCount: Int? = null) : EnrichmentUiState
    data class Error(val message: String) : EnrichmentUiState
}

class EnrichmentViewModel(application: Application) : AndroidViewModel(application) {

    private val settingsRepo = SettingsRepository(application)

    private val _uiState = MutableStateFlow<EnrichmentUiState>(EnrichmentUiState.Loading)
    val uiState: StateFlow<EnrichmentUiState> = _uiState

    init {
        loadPreview()
    }

    fun loadPreview() {
        viewModelScope.launch {
            _uiState.value = EnrichmentUiState.Loading
            try {
                val url = settingsRepo.serverUrl.first()
                val apiKey = settingsRepo.apiKey.first()
                val api = HubApi(url, apiKey)
                val preview = api.enrichmentPreview()
                _uiState.value = EnrichmentUiState.Success(preview.proposals)
            } catch (e: Exception) {
                _uiState.value = EnrichmentUiState.Error(e.message ?: "Failed to load proposals")
            }
        }
    }

    fun applyEnrichment() {
        viewModelScope.launch {
            val currentState = _uiState.value
            if (currentState is EnrichmentUiState.Success) {
                try {
                    val url = settingsRepo.serverUrl.first()
                    val apiKey = settingsRepo.apiKey.first()
                    val api = HubApi(url, apiKey)
                    val result = api.enrichmentApply()
                    _uiState.value = EnrichmentUiState.Success(emptyList(), appliedCount = result.updated)
                } catch (e: Exception) {
                    _uiState.value = EnrichmentUiState.Error(e.message ?: "Failed to apply enrichments")
                }
            }
        }
    }
}
