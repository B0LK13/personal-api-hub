package dev.pixel.personalapihub.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import dev.pixel.personalapihub.data.model.Task
import dev.pixel.personalapihub.data.model.TaskSummary
import kotlinx.coroutines.flow.first
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

private val Context.cacheDataStore: DataStore<Preferences> by preferencesDataStore(name = "dashboard_cache")

/** Snapshot of the last successful dashboard fetch, for offline display. */
data class CachedSnapshot(
    val items: List<Task>,
    val summary: TaskSummary?,
    val updatedAt: String?,
    val motdStatus: String = "ok",
    val motdMessage: String = "System secure",
    val securitySeverity: String = "ok",
    val securityAlertCount: Int = 0
)

/**
 * Persists the last good dashboard data: open tasks in Room, summary + timestamp
 * in DataStore. Used to render the dashboard when the server is unreachable.
 */
class CacheStore(context: Context) {

    private val appContext = context.applicationContext
    private val dao = AppDatabase.get(appContext).taskDao()
    private val json = Json { ignoreUnknownKeys = true }

    private object Keys {
        val SUMMARY = stringPreferencesKey("summary_json")
        val UPDATED_AT = stringPreferencesKey("updated_at")
        val MOTD_STATUS = stringPreferencesKey("motd_status")
        val MOTD_MESSAGE = stringPreferencesKey("motd_message")
        val SECURITY_SEVERITY = stringPreferencesKey("security_severity")
        val SECURITY_ALERT_COUNT = stringPreferencesKey("security_alert_count")
    }

    suspend fun save(
        items: List<Task>,
        summary: TaskSummary?,
        updatedAt: String?,
        motdStatus: String = "ok",
        motdMessage: String = "System secure",
        securitySeverity: String = "ok",
        securityAlertCount: Int = 0
    ) {
        dao.replaceAll(items.map { it.toCached() })
        appContext.cacheDataStore.edit { prefs ->
            if (summary != null) prefs[Keys.SUMMARY] = json.encodeToString(summary)
            if (updatedAt != null) prefs[Keys.UPDATED_AT] = updatedAt
            prefs[Keys.MOTD_STATUS] = motdStatus
            prefs[Keys.MOTD_MESSAGE] = motdMessage
            prefs[Keys.SECURITY_SEVERITY] = securitySeverity
            prefs[Keys.SECURITY_ALERT_COUNT] = securityAlertCount.toString()
        }
    }

    suspend fun load(): CachedSnapshot {
        val items = dao.getAll().map { it.toTask() }
        val prefs = appContext.cacheDataStore.data.first()
        val summary = prefs[Keys.SUMMARY]?.let {
            runCatching { json.decodeFromString<TaskSummary>(it) }.getOrNull()
        }
        val status = prefs[Keys.MOTD_STATUS] ?: "ok"
        val message = prefs[Keys.MOTD_MESSAGE] ?: "System secure"
        val severity = prefs[Keys.SECURITY_SEVERITY] ?: "ok"
        val alertCount = prefs[Keys.SECURITY_ALERT_COUNT]?.toIntOrNull() ?: 0
        return CachedSnapshot(items, summary, prefs[Keys.UPDATED_AT], status, message, severity, alertCount)
    }
}
