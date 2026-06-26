package dev.pixel.personalapihub

import android.app.Application
import android.content.Intent
import android.os.Build
import androidx.core.content.ContextCompat
import dev.pixel.personalapihub.data.api.HubApiProvider
import dev.pixel.personalapihub.data.repository.SettingsRepository
import dev.pixel.personalapihub.service.HubServerService
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking

class PersonalApiHubApplication : Application() {

    lateinit var settingsRepository: SettingsRepository
        private set

    lateinit var hubApiProvider: HubApiProvider
        private set

    override fun onCreate() {
        super.onCreate()
        settingsRepository = SettingsRepository(this)
        val url = runBlocking { settingsRepository.serverUrl.first() }
        hubApiProvider = HubApiProvider(url)

        startHubServerService()
    }

    private fun startHubServerService() {
        val intent = Intent(this, HubServerService::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            ContextCompat.startForegroundService(this, intent)
        } else {
            startService(intent)
        }
    }
}
