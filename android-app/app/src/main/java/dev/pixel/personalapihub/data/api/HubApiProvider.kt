package dev.pixel.personalapihub.data.api

class HubApiProvider(initialBaseUrl: String, initialApiKey: String = "") {

    private var baseUrl: String = initialBaseUrl
    private var apiKey: String = initialApiKey

    var api: HubApiClient = HubApi(initialBaseUrl, initialApiKey)
        internal set

    fun update(baseUrl: String, apiKey: String) {
        this.baseUrl = baseUrl
        this.apiKey = apiKey
        api = HubApi(baseUrl, apiKey)
    }

    fun updateBaseUrl(baseUrl: String) {
        update(baseUrl, apiKey)
    }
}
