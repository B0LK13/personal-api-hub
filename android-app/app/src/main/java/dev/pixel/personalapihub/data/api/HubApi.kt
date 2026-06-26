@file:OptIn(kotlinx.serialization.ExperimentalSerializationApi::class)

package dev.pixel.personalapihub.data.api

import dev.pixel.personalapihub.data.model.EnrichmentPreview
import dev.pixel.personalapihub.data.model.EnrichmentResult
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
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.contentType
import io.ktor.http.isSuccess
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json

class HubApi(baseUrl: String) {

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

    suspend fun getStatus(): WorkstationStatus = client.get("/status").body()

    suspend fun getCurrentTasks(): TaskListResponse = client.get("/tasks/current").body()

    suspend fun getTask(id: Int): TaskResponse = client.get("/tasks/$id").body()

    suspend fun createTask(patch: TaskPatch): TaskResponse =
        client.post("/tasks") { setBody(patch) }.body()

    suspend fun updateTask(id: Int, patch: TaskPatch): TaskResponse =
        client.patch("/tasks/$id") { setBody(patch) }.body()

    suspend fun deleteTask(id: Int): TaskResponse = client.delete("/tasks/$id").body()

    suspend fun enrichmentPreview(): EnrichmentPreview =
        client.get("/tasks/enrich/preview").body()

    suspend fun enrichmentApply(): EnrichmentResult =
        client.post("/tasks/enrich/apply").body()
}
