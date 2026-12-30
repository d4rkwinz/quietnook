# Codebase Analysis: probe-audio-service

Generated: 2026-12-30
Scope: M0 change 2. Play the change 1 signal core through a Media3 `MediaSessionService` in a bare native Android Activity: an AAR with the `AudioTrack` render thread, a lock-free command hand-off and its two-thread test, basic instruments, event log and private export; the APK; the exact manifest; pinned versions; CI that builds and keeps the APK and AAR; an adb procedure for the early device check. Proposal only; no code, Gradle, emulator or phone was run.

## Code Facts
- [Direct] Change 2 of the plan is `feat/probe-audio-service`, titled `feat(probe): play the core through a media service in a native activity`, checked at (a) and (b) smoke; the early device check follows it with no PR: 60 minutes locked and unplugged on speaker, underruns, survival, clock against the Mac, allocations; its numbers stay outside the comparison — `.dev/changes/probe-signal-core/plan.md:31-32`, `plan.md:21`
- [Direct] Stop rule: if the early check fails, fix the engine or report failure before the Expo shell — `.dev/changes/probe-signal-core/plan.md:39`
- [Direct] Fairness rules: one AAR consumed by coordinate, one toolchain (JDK 17, Gradle 9.4.1, AGP 9.2.1, Kotlin 2.2.10), same SDK levels, permissions and service declaration from the AAR's manifest, release build with R8 signed with the local debug key, never distributed — `.dev/changes/probe-signal-core/plan.md:13-16`
- [Direct] Pins: compileSdk 37, targetSdk 36, minSdk 24, build tools 37.0.0, Media3 1.11.2; "Compose: BOM chosen in change 2, not checked yet" — `.dev/changes/probe-signal-core/plan.md:51-56`
- [Direct] Lead-settled: native UI toolkit Compose (L5); adb control through a DUMP-protected receiver (L7); export through a DUMP-protected content provider (L8); two temporary internal application IDs (L15) — `.dev/changes/probe-signal-core/plan.md:176-186`
- [Direct] Instruments, times as `elapsedRealtimeNanos` offsets, no time of day, preallocated ring drained by a logger thread every second; export through a versioned allowlist that refuses other fields, tested in change 2; device fields and the never-list; route names and addresses never read — `.dev/changes/probe-signal-core/plan.md:131-138`
- [Direct] Owner decisions O4 (use of the personal phone) and O7 (phone model, Android version, headphones, recorder) are open and needed for the early check and change 2 — `.dev/changes/probe-signal-core/plan.md:163-166`
- [Direct] Core API for change 2: `Mixer(profile)`, `setLevel`, `switchRoom`, `setMuted`, `scheduleChirp`, `render(out, frames)`, read-only counters; all calls from one thread; change 2 adds the lock-free hand-off and its two-thread test; mono float at `ProbeProfile.sampleRate` — `.dev/changes/probe-signal-core/blueprint.md:144-152`
- [Direct] Change 1 is in progress on this branch's base: `probe/core` has `ProbeProfile` and the generators; the mixer is not committed yet — ran: `find probe -type f` at `ba3b05b`
- [Direct] The `probe/` root is JVM-only today: `mavenCentral()` and `gradlePluginPortal()` only, `include(":core")`, catalog with Kotlin 2.2.10 only, `jvmToolchain(17)` and `LockMode.STRICT` in the core build — `probe/settings.gradle.kts:1-17`, `probe/gradle/libs.versions.toml:2-5`, `probe/core/build.gradle.kts:7-19`
- [Direct] Change 1's contract checks that `probe/settings.gradle.kts` and `probe/gradle/libs.versions.toml` contain no `com.android.` or `androidx.` text — `.dev/changes/probe-signal-core/criteria.json` (criterion `no-android-dependency`)
- [Direct] Change 1 deferred Gradle verification metadata to change 2, when Android dependencies arrive — `.dev/changes/probe-signal-core/proposal.md:54`
- [Direct] Architecture: one serialized native owner; output scheduled on the audio clock with preallocated buffers; no disk, locks or UI calls on render callbacks; recovery requires visible user action before sound — `ARCHITECTURE.md:16`, `ARCHITECTURE.md:20`
- [Direct] Disable cloud backup by proposal — `DATA_MODEL.md:16`
- [Direct] The R mix vector [64, 38, 33, 12, 47] is illustrative — `DATA_MODEL.md:3`, `DATA_MODEL.md:12`
- [Direct] QN-01 records underruns and UI stalls; QN-02 compares output with lifecycle timestamps through locks, focus loss and route removal — `docs/spec.md:7-8`
- [Direct] Delivery: release-like configurations without debugger; stop on exposure above trial limits; keep temporary IDs internal — `docs/delivery.md:23`, `docs/delivery.md:32`, `docs/delivery.md:34`
- [Direct] D8 allows the M0 feasibility trial; release, distribution and spending need separate Owner decisions — `docs/context.md:14`
- [Direct] Repository CI convention: first-party actions by major tag, `persist-credentials: false`, `permissions: contents: read` — `.github/workflows/pr-naming.yml:7-8`, `.github/workflows/pr-naming.yml:22-24`
- [Direct] The process contract still says there is no application code and no build gate — `.orpus/protocol/process-contract.md:14`
- [Direct] Reviewer-kind sessions may write only under `.orpus/reports/` — `.orpus/config.toml:37`
- [Direct] The tester hook misread a regex group followed by `*` as a write to the harness settings; change 1 rewrote it as `{0,}` — ran: `git log -1 f88483e`
- [Direct] Media3 1.11.2 is the newest stable session release (1.12.0 is at rc02); its POM needs kotlin-stdlib 2.2.10; AAR minSdk 23, minCompileSdk 36 — ran: Google Maven metadata, POM and AAR read on 2026-12-30 (https://dl.google.com/android/maven2/androidx/media3/media3-session/maven-metadata.xml)
- [Direct] `media3-common` 1.11.2 merges `uses-permission android.permission.ACCESS_NETWORK_STATE` — ran: read `AndroidManifest.xml` of https://dl.google.com/android/maven2/androidx/media3/media3-common/1.11.2/media3-common-1.11.2.aar
- [Direct] `media3-session` 1.11.2 merges an exported `androidx.media3.session.BluetoothValidationActivity` protected by `android.permission.BLUETOOTH_PRIVILEGED`, with a `content://media/internal/audio/media/` VIEW filter — ran: read `AndroidManifest.xml` of https://dl.google.com/android/maven2/androidx/media3/media3-session/1.11.2/media3-session-1.11.2.aar
- [Direct] AndroidX Core 1.18.0 declares and uses the signature permission `${applicationId}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`; ProfileInstaller 1.4.0 adds a `DUMP`-protected exported receiver and a non-exported startup provider; Emoji2 1.7.0 and Lifecycle Process 2.10.0 add startup initializers — ran: read the manifests of their AARs on Google Maven
- [Direct] Compose BOM 2026.12.00 and 2026.11.01 map to ui 1.13.1 and 1.13.0, whose AAR metadata needs `minCompileSdk=37`, `minCompileMinorSdk=1`; BOM 2026.09.00 maps to ui and foundation 1.12.1 (`minCompileSdk=37`, minor 0, AGP 9.1.0+, kotlin-stdlib 2.1.20) and material3 1.4.0 (`minCompileSdk=35`) — ran: BOM POMs and AARs on Google Maven
- [Direct] AGP 9.2 supports API levels up to 37.0 — https://developer.android.com/build/releases/agp-9-2-0-release-notes (cited in `.dev/changes/probe-signal-core/plan.md:51`)
- [Direct] activity-compose 1.13.1 needs minCompileSdk 36, AGP 8.9.1+, kotlin-stdlib 2.1.20 — ran: POM and AAR on Google Maven
- [Direct] The newest stable AGP is 9.5.3; the plan holds 9.2.1 for the Expo SDK 58 pairing — ran: https://dl.google.com/android/maven2/com/android/tools/build/gradle/maven-metadata.xml
- [Direct] `system-images;android-37.0;google_apis;arm64-v8a` is in the stable channel — ran: https://dl.google.com/android/repository/sys-img/google_apis/sys-img2-3.xml
- [Direct] Media session notifications are exempt from the `POST_NOTIFICATIONS` runtime permission — https://developer.android.com/develop/ui/views/notifications/notification-permission
- [Direct] `mediaPlayback` services need `FOREGROUND_SERVICE` and `FOREGROUND_SERVICE_MEDIA_PLAYBACK` and have no runtime prerequisite — https://developer.android.com/develop/background-work/services/fgs/service-types
- [Direct] Media3's guide declares the service exported with the `androidx.media3.session.MediaSessionService` action, and needs a `MEDIA_BUTTON` receiver and `onPlaybackResumption` for playback resumption, which is off by default; it does not say why the service is exported — https://developer.android.com/media/media3/session/background-playback
- [Direct] On Android 17 every app playing audio needs a visible Activity or a non-short foreground service; the while-in-use rule applies to target 37, or to any app in `enable` and `throw` hardening modes — https://developer.android.com/about/versions/17/changes/bg-audio
- [Direct] From API 31 an app may start a foreground service while it has a visible Activity — https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start
- [Inferred] Media3 resolves a `SessionToken` for a service component through `PackageManager` intent queries, so the service keeps its `MediaSessionService` intent filter even when not exported (given that a component's own app sees its non-exported components); task 3.3 and the emulator smoke confirm it
- [Unknown] Does `apkanalyzer manifest print` show `foregroundServiceType` as `mediaPlayback` or as a number? — searched: not run (no SDK use in this proposal)
- [Unknown] Does the GitHub `ubuntu-latest` image ship `sdkmanager` under `$ANDROID_HOME/cmdline-tools/latest` with licences accepted? — searched: not run
- [Unknown] Which Kotlin standard library does the app resolve with Compose BOM 2026.09.00 and Media3 1.11.2? — searched: POMs only (2.1.20 to 2.2.10 requested); needs Gradle
- [Unknown] Which phone and Android version will the early check run on? — searched: plan O7 (open)

## Execution Flow
1. **Entry**: `probe/app/.../ProbeActivity.kt` (Play tapped) or `probe/engine/.../command/ProbeCommandReceiver.kt:onReceive` (adb broadcast, `DUMP` only): the request reaches `ProbeController` on the main thread.
2. **Step**: `session/ProbeController.kt`: refuses Play when no Activity is visible; validates levels, slots and rooms with `CommandValidator`; sends Play to the `MediaController`; offers other commands to `CommandQueue`.
3. **Step**: `session/ProbeSessionService.kt` and `session/ProbePlayer.kt`: Media3 sees the player playing and runs the service in the foreground with type `mediaPlayback`; the player starts `RenderThread`.
4. **Step**: `render/RenderLoop.kt`: per 480-frame block, drain the queue into the core `Mixer`, render, write to `AudioTrackSink` (blocking), record instruments into `EventRing`.
5. **Step**: `instrument/LoggerThread.kt`: every second and on lifecycle events, drain the ring and append allowlisted JSON lines to `files/probe-runs/<run id>.jsonl`; device samples every 60 s.
6. **Exit**: `export/ProbeExportProvider.kt`: `adb shell content query` reads the status row; `adb shell content read` reads `run/<run id>`, also after Stop or a force-stop.

## Affected Files
| File | Why |
|------|-----|
| `probe/build.gradle.kts` (new) | Shared plugin classloader for Kotlin JVM, AGP and Compose compiler |
| `probe/settings.gradle.kts`, `probe/settings-gradle.lockfile` | `google()`, new modules |
| `probe/gradle/libs.versions.toml` | AGP, Media3, Compose BOM, activity-compose |
| `probe/gradle.properties`, `probe/.gitignore` | AndroidX; `local.properties` ignored |
| `probe/gradle/verification-metadata.xml` (new) | Artifact checksums |
| `probe/engine/**` (new) | AAR |
| `probe/app/**` (new) | APK |
| `.github/workflows/probe-android.yml` (new) | CI job `probe-android` |
| `.dev/project.md`, `.orpus/protocol/process-contract.md` | Probe-only Android build gate |

## Conventions to Follow
- Branch and titles `type(scope): summary`, checked with `node .github/pr-naming/standard.cjs check` — `.dev/project.md` (Git)
- First-party actions by major tag, third-party by commit, least permissions — `.github/workflows/pr-naming.yml:7-24`, change 1 blueprint "CI workflow layout"
- Probe code under package `quietnook.probe.*`; probe values in one declared config tested against the blueprint table — `.dev/changes/probe-signal-core/blueprint.md:154-173`
- Evidence boundary header in every test file — `.dev/changes/probe-signal-core/tasks.md:316`
- English prose, bilingual UI strings, relative links — `AGENTS.md:3`

## Tests Covering the Flow
- None for Android yet. Change 1's 24 core tests cover the `Mixer` on one thread — `.dev/changes/probe-signal-core/tasks.md:321-324`
