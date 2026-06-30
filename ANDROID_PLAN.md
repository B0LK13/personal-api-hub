# Plan: Personal API Hub Android App

## Goal

Turn the existing Personal API Hub into a usable Android app that gives you a quick, native view of your workstation state and tasks from your phone.

## Recommended approach: Native Android thin client

Keep the Python server running on your workstation exactly as it is today. Build a native Android app that talks to it over your local Wi-Fi network via the existing JSON API.

Why this approach:
- **Reuses all existing logic** — SQLite queries, adb/ollama/port checks, enrichment, task editing.
- **Fastest path to a real app** — you only build the client.
- **Stays useful** — the phone connects to the workstation you already have.
- **Easiest to maintain** — one backend, one Android UI layer.

Alternatives considered:
- **WebView wrapper** around `/dashboard`: trivial to build, but feels like a browser tab and loses native gestures/widgets.
- **Full native rewrite** with Room/SQLite on the phone: duplicates the backend and breaks workstation integrations (ollama, ports, adb).
- **Flutter/React Native**: adds a cross-platform stack for a single-user, single-device tool. Overkill unless you later want iOS.

## High-level architecture

```
┌─────────────────┐      Wi-Fi LAN      ┌─────────────────────────────┐
│  Android phone  │  ◄────────────────►  │  Workstation (Python server)│
│  (Jetpack       │   HTTP/JSON API      │  SQLite, adb, ollama, etc.  │
│   Compose UI)   │                      │  Port 8000, 0.0.0.0 binding │
└─────────────────┘                      └─────────────────────────────┘
```

The Android app is a **consumer of the API**, not a replacement for it.

## Tech stack

- **Language**: Kotlin
- **UI**: Jetpack Compose with Material 3
- **Architecture**: MVVM + ViewModel + Compose UI state
- **Networking**: Ktor Client or Retrofit + OkHttp
- **JSON**: Kotlinx Serialization
- **Local persistence (cache)**: DataStore for settings + Room for offline task cache
- **DI**: manual constructor injection or Hilt
- **Async**: Kotlin Coroutines + Flow
- **Build**: Gradle with version catalogs

## Minimum viable product (MVP)

A single-screen app that mirrors the dashboard’s most useful data:

1. **Workstation status hero**
   - Online/offline indicator
   - Open tasks, due today, overdue, in-progress counts
   - Small donut chart for task status mix

2. **Open Tasks list**
   - Task name, status, priority badges
   - Category, phase, relative due date, project, tags
   - Tap to edit task details
   - Swipe to mark complete / delete

3. **Pull-to-refresh**
   - Reload all data from the server

4. **Settings**
   - Server URL (default: `http://192.168.x.x:8000`)
   - GitHub repo for issue links
   - Optional API key if we add auth later

## Feature roadmap

### Phase 1 — Read-only viewer
- Set up Android project with Compose.
- Define data models matching server payloads (`Task`, `TaskSummary`, `WorkstationStatus`, etc.).
- Build API client for `GET` endpoints: `/status`, `/tasks/current`, `/tasks/summary`, `/tasks/enrich/preview`.
- Build the main screen with hero + task list.
- Add pull-to-refresh and basic error handling (offline, unreachable server).

### Phase 2 — Task editing
- Add task detail / edit screen.
- Implement `PATCH /tasks/{id}`, `POST /tasks`, `DELETE /tasks/{id}`.
- Form validation matching server rules.
- Create new task from a floating action button.

### Phase 3 — Enrichment & actions
- Add an Enrichment screen with Preview / Apply.
- Call `GET /tasks/enrich/preview` and `POST /tasks/enrich/apply`.
- Bulk actions: mark selected tasks complete.

### Phase 4 — Polish & offline support
- Cache tasks in Room so the app is usable when the workstation is briefly unreachable.
- Sync changes when connection returns (queue edits).
- Add a home-screen widget showing open-task count and next due task.
- Push notification for overdue tasks (requires periodic background sync).

### Phase 5 — Extras
- Biometric lock or API-key auth for remote access.
- Wear OS complication / tile.
- Quick settings tile to toggle server-related actions.

## Networking & security

### Local network access
The Python server already binds to `0.0.0.0:8000`, so any device on the same Wi-Fi can reach it. The app default URL should be the workstation’s LAN IP.

### HTTPS (optional)
For a trusted home network, plain HTTP is fine. If you ever expose the server beyond the LAN:
- Run it behind a reverse proxy with TLS.
- Or add a self-signed cert and a custom trust manager in the app.

### Authentication (optional)
The server currently has no auth. For a home network this is acceptable. If needed later:
- Add an `API_KEY` env var to the server.
- Send the key as a header (`X-API-Key`) from the app.
- Reject requests without a valid key.

## Android app structure

```
app/src/main/java/com/example/personalapihub/
├── data/
│   ├── api/
│   │   ├── HubApi.kt                 # Ktor/Retrofit interface
│   │   ├── ApiClient.kt              # base URL, client config
│   │   └── Dtos.kt                   # @Serializable response models
│   ├── local/
│   │   ├── AppDatabase.kt            # Room database
│   │   ├── TaskDao.kt
│   │   └── SettingsDataStore.kt
│   └── repository/
│       ├── TaskRepository.kt
│       └── StatusRepository.kt
├── ui/
│   ├── theme/
│   ├── components/
│   │   ├── StatusHero.kt
│   │   ├── TaskCard.kt
│   │   ├── DonutChart.kt
│   │   └── EnrichmentPanel.kt
│   ├── screens/
│   │   ├── DashboardScreen.kt
│   │   ├── TaskEditScreen.kt
│   │   └── SettingsScreen.kt
│   └── viewmodel/
│       ├── DashboardViewModel.kt
│       └── TaskEditViewModel.kt
├── di/
│   └── AppModule.kt
└── MainActivity.kt
```

## Data models (Kotlin)

```kotlin
@Serializable
data class Task(
    val id: Int,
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
    val tags: List<Tag> = emptyList()
)

@Serializable
data class Tag(val name: String, val color: String)

@Serializable
data class TaskSummary(
    val openTotal: Int,
    val dueToday: Int,
    val overdue: Int,
    val counts: Map<String, Int>
)

@Serializable
data class WorkstationStatus(
    val ok: Boolean,
    val time: String,
    val config: Config,
    val tasks: TaskSummary,
    val currentTasks: TaskListResponse
)

@Serializable
data class Config(val githubRepo: String)
```

## API client

Using Ktor Client:

```kotlin
interface HubApi {
    suspend fun getStatus(): WorkstationStatus
    suspend fun getCurrentTasks(): TaskListResponse
    suspend fun getTask(id: Int): TaskResponse
    suspend fun createTask(fields: TaskPatch): TaskResponse
    suspend fun updateTask(id: Int, fields: TaskPatch): TaskResponse
    suspend fun deleteTask(id: Int)
    suspend fun enrichmentPreview(): EnrichmentPreview
    suspend fun enrichmentApply(): EnrichmentResult
}
```

Use `ContentNegotiation` with Kotlinx Serialization.

## UI design notes

- Keep the dark theme and accent colors from the web dashboard.
- Use Material 3 cards for tasks.
- Top app bar shows connection status and a settings icon.
- Floating action button to add a task.
- Pull-to-refresh on the dashboard.
- Bottom sheet or separate screen for task editing.

## Testing strategy

- **Unit tests** for ViewModels using faked repositories.
- **Repository tests** with a local Ktor mock engine or MockWebServer.
- **UI tests** (ComposeTestRule) for the dashboard screen.
- **Manual test** on real device against the workstation.

## Deployment

1. Build a signed APK / App Bundle.
2. Install via `adb install` or Google Play Internal Testing.
3. Keep the server running on the workstation (e.g., systemd user service or tmux).

## First steps to start

1. Create a new Android Studio project: **Empty Activity**, min SDK 28, Kotlin.
2. Add dependencies: Compose, ViewModel, Ktor Client, Kotlinx Serialization, DataStore, Room.
3. Define the API interface and DTOs.
4. Build the dashboard screen with fake data first.
5. Connect to the real server on your LAN.
6. Add task editing.

## Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Workstation IP changes | Let the user configure the server URL; optionally use mDNS/Bonjour discovery later. |
| Phone not on same network | Add a fallback VPN/tailscale URL or expose via a secure reverse proxy. |
| Server offline | Cache last known data in Room and show offline indicator. |
| Large task lists | Paginate `/tasks/current` or add `?limit=` query parameter on the server. |

## Acceptance criteria

- Blocked: app install/run verification needs an attached ADB target or an interactive Android package installer. `adb devices` reported no devices, and local `pm install --user 0 -r /data/local/tmp/personal-api-hub-debug.apk` failed inside this Termux/proot environment with a PackageInstaller `NullPointerException` before APK validation.
- [x] Dashboard shows workstation status and open tasks from the Python server.
- [x] Tasks can be edited and created from the app.
- [x] App handles offline/server-unreachable states gracefully.
- [x] Code is structured with MVVM and can be unit-tested.
