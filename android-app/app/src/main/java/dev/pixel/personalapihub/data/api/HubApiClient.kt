package dev.pixel.personalapihub.data.api

import dev.pixel.personalapihub.data.model.AuditFailuresResponse
import dev.pixel.personalapihub.data.model.EnrichmentPreview
import dev.pixel.personalapihub.data.model.EnrichmentResult
import dev.pixel.personalapihub.data.model.MotdResponse
import dev.pixel.personalapihub.data.model.PortResponse
import dev.pixel.personalapihub.data.model.SecurityAuditResponse
import dev.pixel.personalapihub.data.model.TaskListResponse
import dev.pixel.personalapihub.data.model.TaskPatch
import dev.pixel.personalapihub.data.model.TaskResponse
import dev.pixel.personalapihub.data.model.WorkstationStatus

/**
 * Transport-agnostic view of the Personal API Hub server. [HubApi] is the Ktor
 * implementation; tests provide fakes.
 */
interface HubApiClient {
    suspend fun getStatus(): WorkstationStatus
    suspend fun getCurrentTasks(): TaskListResponse
    suspend fun getPorts(): PortResponse
    suspend fun getAuditFailures(): AuditFailuresResponse
    suspend fun getMotd(): MotdResponse
    suspend fun getSecurityAudit(): SecurityAuditResponse
    suspend fun getTask(id: Int): TaskResponse
    suspend fun createTask(patch: TaskPatch): TaskResponse
    suspend fun updateTask(id: Int, patch: TaskPatch): TaskResponse
    suspend fun deleteTask(id: Int): TaskResponse
    suspend fun enrichmentPreview(): EnrichmentPreview
    suspend fun enrichmentApply(): EnrichmentResult
}
