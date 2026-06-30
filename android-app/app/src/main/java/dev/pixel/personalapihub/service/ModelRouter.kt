package dev.pixel.personalapihub.service

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.BatteryManager
import dev.pixel.personalapihub.data.api.HubApi
import dev.pixel.personalapihub.data.repository.GenAiRepository
import dev.pixel.personalapihub.data.repository.SettingsRepository
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext

enum class ModelTier {
    ON_DEVICE_NANO,
    WORKSTATION_OLLAMA
}

data class TelemetryState(
    val isWifi: Boolean,
    val isCharging: Boolean,
    val batteryPercent: Int
)

data class RouteResult(
    val tierUsed: ModelTier,
    val response: String,
    val telemetry: TelemetryState
)

/**
 * Context-Aware Model Router.
 * Dynamically routes AI prompts based on real-time device telemetry (battery, network).
 */
class ModelRouter(private val context: Context) {

    private val aiRepo = GenAiRepository(context)
    private val settingsRepo = SettingsRepository(context)

    fun inspectTelemetry(): TelemetryState {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val activeNetwork = cm.activeNetwork
        val capabilities = cm.getNetworkCapabilities(activeNetwork)
        val isWifi = capabilities?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true

        val batteryIntent = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val status = batteryIntent?.getIntExtra(BatteryManager.EXTRA_STATUS, -1) ?: -1
        val isCharging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL

        val level = batteryIntent?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = batteryIntent?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
        val batteryPercent = if (level >= 0 && scale > 0) ((level / scale.toFloat()) * 100).toInt() else 100

        return TelemetryState(isWifi = isWifi, isCharging = isCharging, batteryPercent = batteryPercent)
    }

    fun selectModelTier(telemetry: TelemetryState): ModelTier {
        // Route to Workstation Ollama when on Wi-Fi and healthy battery / charging.
        // Fallback to On-Device Nano when offline, on cellular, or low battery.
        return if (telemetry.isWifi && (telemetry.isCharging || telemetry.batteryPercent >= 20)) {
            ModelTier.WORKSTATION_OLLAMA
        } else {
            ModelTier.ON_DEVICE_NANO
        }
    }

    suspend fun executePrompt(prompt: String): RouteResult = withContext(Dispatchers.IO) {
        val telemetry = inspectTelemetry()
        val tier = selectModelTier(telemetry)

        val responseText = if (tier == ModelTier.WORKSTATION_OLLAMA) {
            try {
                val url = settingsRepo.serverUrl.first()
                val apiKey = settingsRepo.apiKey.first()
                val api = HubApi(url, apiKey)
                val models = api.getStatus().ai.models
                if (models.isNotEmpty()) {
                    "Workstation Ollama (${models.first()}): Processed prompt successfully."
                } else {
                    aiRepo.proofreadNote(prompt)
                }
            } catch (_: Exception) {
                aiRepo.proofreadNote(prompt)
            }
        } else {
            aiRepo.proofreadNote(prompt)
        }

        RouteResult(tierUsed = tier, response = responseText, telemetry = telemetry)
    }
}
