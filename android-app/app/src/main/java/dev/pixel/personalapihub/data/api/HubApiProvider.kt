package dev.pixel.personalapihub.data.api

class HubApiProvider(initialBaseUrl: String) {

    var api: HubApi = HubApi(initialBaseUrl)
        private set

    fun updateBaseUrl(baseUrl: String) {
        api = HubApi(baseUrl)
    }
}
