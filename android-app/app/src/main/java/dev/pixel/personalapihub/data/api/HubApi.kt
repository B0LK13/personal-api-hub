@file:OptIn(kotlinx.serialization.ExperimentalSerializationApi::class)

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
import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.engine.cio.CIO
import io.ktor.client.plugins.ClientRequestException
import io.ktor.client.plugins.HttpRequestRetry
import io.ktor.client.plugins.HttpResponseValidator
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.plugins.defaultRequest
import io.ktor.client.request.delete
import io.ktor.client.request.get
import io.ktor.client.request.patch
import io.ktor.client.request.post
import io.ktor.client.request.header
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.contentType
import io.ktor.http.isSuccess
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json

class HubApi(baseUrl: String, apiKey: String = "") : HubApiClient {

    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
        explicitNulls = false
    }

    private val client = HttpClient(CIO) {
        expectSuccess = false
        install(ContentNegotiation) {
            json(json)
        }
        install(HttpTimeout) {
            requestTimeoutMillis = 15_000
            connectTimeoutMillis = 2_000
        }
        defaultRequest {
            url(baseUrl.removeSuffix("/"))
            contentType(ContentType.Application.Json)
            if (apiKey.isNotBlank()) {
                header("X-API-Key", apiKey)
            }
        }
        install(HttpRequestRetry) {
            maxRetries = 3
            retryOnExceptionIf { _, cause ->
                cause is java.io.IOException || cause is java.util.concurrent.TimeoutException
            }
            exponentialDelay()
        }
        HttpResponseValidator {
            validateResponse { response ->
                if (!response.status.isSuccess()) {
                    val body = response.body<TaskResponse>()
                    throw ClientRequestException(
                        response,
                        body.error ?: "HTTP ${response.status.value}"
                    )
                }
            }
        }
    }

    override suspend fun getStatus(): WorkstationStatus = client.get("/status").body()

    override suspend fun getCurrentTasks(): TaskListResponse = client.get("/tasks/current").body()

    override suspend fun getPorts(): PortResponse = client.get("/ports").body()

    override suspend fun getAuditFailures(): AuditFailuresResponse =
        client.get("/audit/failures").body()

    override suspend fun getMotd(): MotdResponse = client.get("/audit/motd").body()

    override suspend fun getSecurityAudit(): SecurityAuditResponse =
        client.get("/audit/security").body()

    override suspend fun getTask(id: Int): TaskResponse = client.get("/tasks/$id").body()

    override suspend fun createTask(patch: TaskPatch): TaskResponse =
        client.post("/tasks") { setBody(patch) }.body()

    override suspend fun updateTask(id: Int, patch: TaskPatch): TaskResponse =
        client.patch("/tasks/$id") { setBody(patch) }.body()

    override suspend fun deleteTask(id: Int): TaskResponse = client.delete("/tasks/$id").body()

    override suspend fun enrichmentPreview(): EnrichmentPreview =
        client.get("/tasks/enrich/preview").body()

    override suspend fun enrichmentApply(): EnrichmentResult =
        client.post("/tasks/enrich/apply").body()
}
