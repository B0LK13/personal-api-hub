package dev.pixel.personalapihub

import dev.pixel.personalapihub.data.api.HubApiClient
import dev.pixel.personalapihub.data.model.AuditFailuresResponse
import dev.pixel.personalapihub.data.model.EnrichmentPreview
import dev.pixel.personalapihub.data.model.EnrichmentResult
import dev.pixel.personalapihub.data.model.MotdResponse
import dev.pixel.personalapihub.data.model.PortResponse
import dev.pixel.personalapihub.data.model.SecurityAuditResponse
import dev.pixel.personalapihub.data.model.Task
import dev.pixel.personalapihub.data.model.TaskListResponse
import dev.pixel.personalapihub.data.model.TaskPatch
import dev.pixel.personalapihub.data.model.TaskResponse
import dev.pixel.personalapihub.data.model.WorkstationStatus

/** In-memory [HubApiClient] for ViewModel unit tests. */
class FakeHubApi : HubApiClient {
    var status: WorkstationStatus = WorkstationStatus(ok = true)
    var statusError: Throwable? = null
    var taskResponse: TaskResponse = TaskResponse(ok = true)
    var enrichment: EnrichmentPreview = EnrichmentPreview(available = false)

    val createdTasks = mutableListOf<TaskPatch>()
    val updatedTasks = mutableListOf<Pair<Int, TaskPatch>>()
    val deletedIds = mutableListOf<Int>()
    var statusCalls = 0
    var enrichApplyCalls = 0

    override suspend fun getStatus(): WorkstationStatus {
        statusCalls++
        statusError?.let { throw it }
        return status
    }

    override suspend fun getCurrentTasks(): TaskListResponse = status.currentTasks
    override suspend fun getPorts(): PortResponse = PortResponse(available = false)
    override suspend fun getAuditFailures(): AuditFailuresResponse =
        AuditFailuresResponse(available = false)

    override suspend fun getMotd(): MotdResponse = MotdResponse(ok = true)

    override suspend fun getSecurityAudit(): SecurityAuditResponse =
        SecurityAuditResponse(ok = true, severity = "ok")

    override suspend fun getTask(id: Int): TaskResponse = taskResponse

    override suspend fun createTask(patch: TaskPatch): TaskResponse {
        createdTasks += patch
        return TaskResponse(ok = true)
    }

    override suspend fun updateTask(id: Int, patch: TaskPatch): TaskResponse {
        updatedTasks += id to patch
        return TaskResponse(ok = true)
    }

    override suspend fun deleteTask(id: Int): TaskResponse {
        deletedIds += id
        return TaskResponse(ok = true)
    }

    override suspend fun enrichmentPreview(): EnrichmentPreview = enrichment

    override suspend fun enrichmentApply(): EnrichmentResult {
        enrichApplyCalls++
        return EnrichmentResult(ok = true, updated = 1)
    }
}

fun task(
    id: Int,
    name: String = "Task $id",
    status: String = "Todo",
    priority: String = "medium"
): Task = Task(id = id, name = name, status = status, priority = priority)
