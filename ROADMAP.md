# Pixel Workstation & Android Companion — MVP Roadmap

Implementation roadmap for expanding the Personal API Hub and Pixel 10 Pro companion ecosystem with on-device AI, security alerts, and context-aware routing.

---

## Phase 1 — Security & Workflow MOTD Alerts (Quick Win)

Focus: Real-time visibility into workstation health and audit logs via phone notifications and home-screen widgets.

- [ ] **[Security] Extend audit collector in personal-api-hub**
  - Path: `personal_api_hub/server.py`
  - Action: Expose structured JSON security audit metrics and system alerts for push delivery.
- [ ] **[Android] Build Android push notification receiver**
  - Path: `android-app/app/src/main/java/...`
  - Action: Receive workstation security alerts and trigger local push notifications with action buttons.
- [ ] **[Android] Develop Android Glance home-screen widget**
  - Path: `android-app/app/src/main/java/...`
  - Action: Create home-screen widget showing real-time task counts, MOTD security status, and quick refresh button.

---

## Phase 2 — On-Device Vibe Coding Companion (Top Pick)

Focus: Harnessing on-device Gemini Nano for offline summarization, proofreading, and voice-assisted workflows.

- [ ] **[Android] Integrate ML Kit / Gemini Nano datasource wrapper**
  - Path: `android-app/app/src/main/java/...`
  - Action: Add AICore / Gemini Nano dependencies and create wrapper repository for on-device inference.
- [ ] **[Android] Implement "Morning Brief" screen in Jetpack Compose**
  - Path: `android-app/app/src/main/java/...`
  - Action: Build Compose UI rendering offline morning briefings generated from previous session logs.
- [ ] **[Android] Add local note proofreading & formatting**
  - Path: `android-app/app/src/main/java/...`
  - Action: Enable long-press gesture on task notes to trigger on-device AI cleanup and formatting.

---

## Phase 3 — Context-Aware Model Router (Smart Edge)

Focus: Dynamic execution routing across edge device and local workstation LLMs based on real-time hardware telemetry.

- [ ] **[Android] Build Android telemetry observer**
  - Path: `android-app/app/src/main/java/...`
  - Action: Monitor Wi-Fi connectivity, battery level, and charging status to inform model routing decisions.
- [ ] **[Android/AI] Implement dynamic ModelRouter service**
  - Path: `android-app/app/src/main/java/...` & `personal_api_hub/server.py`
  - Action: Dynamically route requests to on-device Gemini Nano when roaming/low-battery or workstation Ollama when connected to LAN.
- [ ] **[Dashboard] Add model selection analytics & route verification**
  - Path: `personal_api_hub/server.py`
  - Action: Expose routing analytics and tier verification panel on `/dashboard`.
