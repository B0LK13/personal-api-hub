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
    val updatedAt: String?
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
    }

    suspend fun save(items: List<Task>, summary: TaskSummary?, updatedAt: String?) {
        dao.replaceAll(items.map { it.toCached() })
        appContext.cacheDataStore.edit { prefs ->
            if (summary != null) prefs[Keys.SUMMARY] = json.encodeToString(summary)
            if (updatedAt != null) prefs[Keys.UPDATED_AT] = updatedAt
        }
    }

    suspend fun load(): CachedSnapshot {
        val items = dao.getAll().map { it.toTask() }
        val prefs = appContext.cacheDataStore.data.first()
        val summary = prefs[Keys.SUMMARY]?.let {
            runCatching { json.decodeFromString<TaskSummary>(it) }.getOrNull()
        }
        return CachedSnapshot(items, summary, prefs[Keys.UPDATED_AT])
    }
}
