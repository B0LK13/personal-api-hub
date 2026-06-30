package dev.pixel.personalapihub.service

import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import androidx.annotation.RequiresApi
import dev.pixel.personalapihub.data.api.HubApi
import dev.pixel.personalapihub.data.local.CacheStore
import dev.pixel.personalapihub.data.repository.SettingsRepository
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

/**
 * Quick Settings Tile Service for Personal API Hub.
 * Exposes workstation status in the Android system shade and allows one-tap refresh.
 */
@RequiresApi(Build.VERSION_CODES.N)
class HubTileService : TileService() {

    private val scope = CoroutineScope(Dispatchers.IO)

    override fun onStartListening() {
        super.onStartListening()
        updateTileState()
    }

    override fun onClick() {
        super.onClick()
        scope.launch {
            try {
                val settings = SettingsRepository(applicationContext)
                val url = settings.serverUrl.first()
                val apiKey = settings.apiKey.first()
                val status = HubApi(url, apiKey).getStatus()

                if (status.currentTasks.available) {
                    CacheStore(applicationContext).save(
                        status.currentTasks.items, status.tasks, status.time
                    )
                }
            } catch (_: Exception) {
            } finally {
                updateTileState()
            }
        }
    }

    private fun updateTileState() {
        val tile = qsTile ?: return
        scope.launch {
            val snapshot = CacheStore(applicationContext).load()
            val openCount = snapshot.summary?.openTotal ?: snapshot.items.size
            tile.label = "Hub: $openCount Open"
            tile.state = if (snapshot.motdStatus == "critical") Tile.STATE_UNAVAILABLE else Tile.STATE_ACTIVE
            tile.updateTile()
        }
    }
}
