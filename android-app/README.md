# Personal API Hub — Android App

A standalone Android port of the [Personal API Hub](../). The Python HTTP server is bundled into the APK and runs as an Android foreground service, so the app works without a separate workstation server.

## What it does

- Runs the Personal API Hub server locally on `127.0.0.1:8000` inside the app.
- Shows workstation status and open tasks.
- Lets you create, edit and delete tasks.
- Relative due dates, project names, tags and GitHub issue links.
- Pull-to-refresh and a settings screen for the server URL.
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
   http://192.168.1.100:8000
   ```

5. (Optional) Set `GitHub repo` to something like `pixel-lab/vibe-coding` so issue numbers become tappable links.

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

To produce a signed release APK, add a signing config to `app/build.gradle.kts` or sign the unsigned APK manually:

```bash
keytool -genkey -v -keystore release.keystore -alias hub -keyalg RSA -validity 10000
zipalign -v 4 app-release-unsigned.apk app-release-aligned.apk
apksigner sign --ks release.keystore --ks-key-alias hub app-release-aligned.apk
```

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
