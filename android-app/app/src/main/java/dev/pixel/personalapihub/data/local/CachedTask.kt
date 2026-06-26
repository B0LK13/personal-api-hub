package dev.pixel.personalapihub.data.local

import androidx.room.Entity
import androidx.room.PrimaryKey
import androidx.room.TypeConverter
import androidx.room.TypeConverters
import dev.pixel.personalapihub.data.model.Tag
import dev.pixel.personalapihub.data.model.Task
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

@Entity(tableName = "cached_tasks")
@TypeConverters(TagListConverter::class)
data class CachedTask(
    @PrimaryKey val id: Int,
    val name: String,
    val status: String,
    val priority: String,
    val category: String?,
    val phase: Int,
    val dueDate: String?,
    val overdue: Boolean,
    val updatedAt: String?,
    val note: String?,
    val notesFull: String?,
    val githubIssue: String?,
    val projectName: String?,
    val tags: List<Tag>
)

fun Task.toCached(): CachedTask = CachedTask(
    id = id,
    name = name,
    status = status,
    priority = priority,
    category = category,
    phase = phase,
    dueDate = dueDate,
    overdue = overdue,
    updatedAt = updatedAt,
    note = note,
    notesFull = notesFull,
    githubIssue = githubIssue,
    projectName = projectName,
    tags = tags
)

fun CachedTask.toTask(): Task = Task(
    id = id,
    name = name,
    status = status,
    priority = priority,
    category = category,
    phase = phase,
    dueDate = dueDate,
    overdue = overdue,
    updatedAt = updatedAt,
    note = note,
    notesFull = notesFull,
    githubIssue = githubIssue,
    projectName = projectName,
    tags = tags
)

class TagListConverter {
    private val json = Json { ignoreUnknownKeys = true }

    @TypeConverter
    fun fromTags(tags: List<Tag>): String = json.encodeToString(tags)

    @TypeConverter
    fun toTags(value: String): List<Tag> = runCatching {
        json.decodeFromString<List<Tag>>(value)
    }.getOrDefault(emptyList())
}
