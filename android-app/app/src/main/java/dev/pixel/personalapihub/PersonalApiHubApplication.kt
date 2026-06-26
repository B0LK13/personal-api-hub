package dev.pixel.personalapihub

import android.app.Application
import android.content.Intent
import android.os.Build
import androidx.core.content.ContextCompat
import dev.pixel.personalapihub.data.api.HubApiProvider
import dev.pixel.personalapihub.data.local.CacheStore
import dev.pixel.personalapihub.data.repository.SettingsRepository
import dev.pixel.personalapihub.service.HubServerService
import dev.pixel.personalapihub.service.OverdueCheckWorker
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking

class PersonalApiHubApplication : Application() {

    lateinit var settingsRepository: SettingsRepository
        private set

    lateinit var hubApiProvider: HubApiProvider
        private set

    val cacheStore: CacheStore by lazy { CacheStore(this) }

    override fun onCreate() {
        super.onCreate()
        settingsRepository = SettingsRepository(this)
        val url = runBlocking { settingsRepository.serverUrl.first() }
        val apiKey = runBlocking { settingsRepository.apiKey.first() }
        hubApiProvider = HubApiProvider(url, apiKey)

        startHubServerService()
        OverdueCheckWorker.schedule(this)
    }

    private fun startHubServerService() {
        val githubRepo = runBlocking { settingsRepository.githubRepo.first() }
        val intent = Intent(this, HubServerService::class.java).apply {
            putExtra(HubServerService.EXTRA_GITHUB_REPO, githubRepo)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            ContextCompat.startForegroundService(this, intent)
        } else {
            startService(intent)
        }
    }
}
