# Personal API Hub — Android App

A standalone Android port of the [Personal API Hub](../). The Python HTTP server is bundled into the APK and runs as an Android foreground service, so the app works without a separate workstation server.

## What it does

- Runs the Personal API Hub server locally on `127.0.0.1:8001` inside the app.
- Shows workstation status and open tasks.
- Lets you create, edit and delete tasks.
- Swipe a task right to complete (with Undo) or left to delete (with confirmation).
- Search and filter the task list by text and status.
- Relative due dates, project names, tags and GitHub issue links.
- Pull-to-refresh and a settings screen for the server URL, API key and connection test.
- Offline cache (Room): the dashboard shows the last-known tasks with an offline banner when the server is unreachable.
- Home-screen widget (Glance) with the open-task count and next due task.
- Periodic background check that notifies you when tasks are overdue.
- Optional remote mode: point the app at a Personal API Hub server running on your workstation or the cloud.

## Requirements

- Android Studio Hedgehog or newer
- Android SDK 34 (compileSdk), minimum Android 9 / API 28
- JDK 17

## First run

1. Open `android-app` in Android Studio.
2. Build and run on a device or emulator.
3. The app starts the bundled server automatically and opens the dashboard.
4. (Optional) Open **Settings** to switch to a remote server URL, e.g.:

   ```text
   http://192.168.1.100:8001
   ```

5. (Optional) Set `GitHub repo` to something like `pixel-lab/vibe-coding` so issue numbers become tappable links.
6. (Optional) Set `API key` if the target server is started with `API_KEY=…`. The app sends it as the `X-API-Key` header; leave it blank for the bundled/LAN server.

## Authentication (remote mode)

The server is unauthenticated by default. To require a key (recommended when exposing it beyond your LAN), start it with an `API_KEY`:

```bash
API_KEY=your-secret python3 -m personal_api_hub --host 0.0.0.0 --port 8001
```

Every request then needs a matching `X-API-Key` header except `/` and `/health` (kept open for health checks). Set the same value in the app's **Settings → API key** and use **Test connection** to confirm it works.

## Project structure

```
app/src/main/java/dev/pixel/personalapihub/
├── data/
│   ├── api/          # Ktor client + dynamic provider
│   ├── model/        # Kotlinx Serialization DTOs
│   └── repository/   # DataStore settings
├── ui/
│   ├── components/   # TaskCard, StatusHero
│   ├── dashboard/    # Dashboard screen + ViewModel
│   ├── settings/     # Settings screen + ViewModel
│   ├── taskedit/     # Create/edit screen + ViewModel
│   └── theme/        # Dark Compose theme
├── MainActivity.kt
├── PersonalApiHubApplication.kt
└── PersonalApiHubApp.kt
```

## Tech stack

- Kotlin
- Jetpack Compose + Material 3
- Ktor Client + Kotlinx Serialization
- DataStore for settings
- MVVM + ViewModel
- Chaquopy (CPython embedded in the APK)
- The bundled Python server uses only the standard library (`http.server`, `sqlite3`, `json`, etc.)

## Building APKs from the command line

You do not need Android Studio to produce an APK. With the Android SDK installed:

```bash
cd android-app
./gradlew assembleDebug   # signed debug APK
./gradlew assembleRelease # unsigned release APK
```

APKs are written to:

- `app/build/outputs/apk/debug/app-debug.apk`
- `app/build/outputs/apk/release/app-release-unsigned.apk`

### Signed release builds

`app/build.gradle.kts` reads signing credentials from a gitignored
`android-app/keystore.properties` (for local builds) or from environment
variables (for CI). When neither is present, `assembleRelease` produces the
unsigned APK above.

1. Create a keystore:

   ```bash
   keytool -genkey -v -keystore release.keystore -alias hub -keyalg RSA -validity 10000
   ```

2. Create `android-app/keystore.properties` (kept out of git):

   ```properties
   storeFile=release.keystore
   storePassword=••••••
   keyAlias=hub
   keyPassword=••••••
   ```

3. Build the signed APK:

   ```bash
   ./gradlew assembleRelease   # → app/build/outputs/apk/release/app-release.apk
   ```

In CI the same fields come from the `KEYSTORE_FILE`, `KEYSTORE_PASSWORD`,
`KEY_ALIAS` and `KEY_PASSWORD` secrets. The `android` job in
`.github/workflows/ci.yml` always assembles a debug APK (uploaded as an
artifact) and additionally assembles a signed release when those secrets are
configured.

### ARM64 Linux / Termux note

Google's Linux Android SDK binaries (including AAPT2) are x86_64-only. On an ARM64 host you can point Gradle at a native AAPT2 by adding this to `gradle.properties`:

```properties
android.aapt2FromMavenOverride=/path/to/native/aapt2
```

On Termux the native binary is available at `/data/data/com.termux/files/usr/bin/aapt2`.

## Notes

- The app uses `android:usesCleartextTraffic="true"` because the bundled server and optional remote servers run on plain HTTP. Do **not** enable this for a production app exposed to the internet.
- If you change the server URL in Settings, the app immediately starts using the new URL.
- In standalone mode the server runs in a foreground service. Workstation-specific status fields (`tmux`, `ollama`, `active_ports`, etc.) will show empty or unavailable values because Android does not have those tools.
- The bundled Python interpreter and standard library make the debug APK larger than a typical Android app.
