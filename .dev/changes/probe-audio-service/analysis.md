# Codebase Analysis: probe-audio-service

Generated: 2026-12-30, revised the same day after the critique of 062fe0e
Scope: M0 change 2. Play the change 1 signal core through a Media3 `MediaSessionService` in a bare native Android Activity with plain Views: an AAR with the `AudioTrack` render thread, a lock-free command hand-off and its two-thread test, instruments, event log and private export; the APK with Play, Stop and one preset; the exact manifest; pinned versions; CI that builds and checks the APK and AAR and publishes nothing; an adb procedure for the early device check with a reader and an AVD rehearsal. Proposal only; no code, Gradle, emulator or phone was run.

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
- [Direct] Repository CI convention: `persist-credentials: false`, `permissions: contents: read`; the existing workflow uses `@v4` tags, which declare Node 20 — `.github/workflows/pr-naming.yml:7-8`, `.github/workflows/pr-naming.yml:22-24`
- [Direct] Commit pins for the new workflow, all declaring `using: node24`: `actions/checkout` v7.0.1 `3d3c42e5aac5ba805825da76410c181273ba90b1`, `actions/setup-java` v6.3.0 `d1374f8ac74474200d16ef8ecee22c7ae7a51880`; `gradle/actions/wrapper-validation` stays at `e8fca55a592a1b6a1217db26eec54c8faaf5aceb` (v6.5.0) — ran: `gh api repos/<owner>/<repo>/git/ref/tags/<tag>` and the tagged `action.yml` on 2026-12-30
- [Direct] The Ubuntu 24.04 runner image lists Android platform `android-37.0` (rev 2), build tools 37.0.0, cmdline-tools 12.0 and platform tools 37.0.3, so the workflow installs no SDK package (Q13 closed) — https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md
- [Direct] The Owner allows no APK on GitHub in any form, artifact or release, because the repository is public (2026-12-30, relayed by the lead)
- [Direct] The process contract still says there is no application code and no build gate — `.orpus/protocol/process-contract.md:14`
- [Direct] Reviewer-kind sessions may write only under `.orpus/reports/` — `.orpus/config.toml:37`
- [Direct] The tester hook misread a regex group followed by `*` as a write to the harness settings; change 1 rewrote it as `{0,}` — ran: `git log -1 f88483e`
- [Direct] Media3 1.11.2 is the newest stable session release (1.12.0 is at rc02); its POM needs kotlin-stdlib 2.2.10; AAR minSdk 23, minCompileSdk 36 — ran: Google Maven metadata, POM and AAR read on 2026-12-30 (https://dl.google.com/android/maven2/androidx/media3/media3-session/maven-metadata.xml)
- [Direct] `media3-common` 1.11.2 merges `uses-permission android.permission.ACCESS_NETWORK_STATE` — ran: read `AndroidManifest.xml` of https://dl.google.com/android/maven2/androidx/media3/media3-common/1.11.2/media3-common-1.11.2.aar
- [Direct] `media3-session` 1.11.2 merges an exported `androidx.media3.session.BluetoothValidationActivity` protected by `android.permission.BLUETOOTH_PRIVILEGED`, with a `content://media/internal/audio/media/` VIEW filter — ran: read `AndroidManifest.xml` of https://dl.google.com/android/maven2/androidx/media3/media3-session/1.11.2/media3-session-1.11.2.aar
- [Direct] Without Compose, the POM graph of media3-session and media3-common 1.11.2 with kotlin-stdlib 2.2.10 has 36 modules and requests kotlin-stdlib 2.2.10 at most. Of their manifests, AndroidX Core 1.9.0 declares and uses the signature permission `${applicationId}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`, ProfileInstaller 1.3.1 adds a `DUMP`-protected exported receiver and a startup provider, and Startup 1.1.1 adds the non-exported provider; the expected permission and exported sets are the same as with Compose — ran: POM walk and AAR manifests on Google Maven, 2026-12-30
- [Direct] Compose BOM 2026.09.00 is the newest whose AARs fit compileSdk 37.0 (ui 1.12.1); it is recorded for change 2b, not used here — ran: BOM POMs and AARs on Google Maven
- [Direct] AGP 9.2 supports API levels up to 37.0 — https://developer.android.com/build/releases/agp-9-2-0-release-notes (cited in `.dev/changes/probe-signal-core/plan.md:51`)
- [Direct] The newest stable AGP is 9.5.3; the plan holds 9.2.1 for the Expo SDK 58 pairing — ran: https://dl.google.com/android/maven2/com/android/tools/build/gradle/maven-metadata.xml
- [Direct] `system-images;android-37.0;google_apis;arm64-v8a` is in the stable channel — ran: https://dl.google.com/android/repository/sys-img/google_apis/sys-img2-3.xml
- [Direct] Media session notifications are exempt from the `POST_NOTIFICATIONS` runtime permission — https://developer.android.com/develop/ui/views/notifications/notification-permission
- [Direct] `mediaPlayback` services need `FOREGROUND_SERVICE` and `FOREGROUND_SERVICE_MEDIA_PLAYBACK` and have no runtime prerequisite — https://developer.android.com/develop/background-work/services/fgs/service-types
- [Direct] Media3's guide declares the service exported with the `androidx.media3.session.MediaSessionService` action, and needs a `MEDIA_BUTTON` receiver and `onPlaybackResumption` for playback resumption, which is off by default; it does not say why the service is exported — https://developer.android.com/media/media3/session/background-playback
- [Direct] On Android 17 every app playing audio needs a visible Activity or a non-short foreground service; the while-in-use rule applies to target 37, or to any app in `enable` and `throw` hardening modes — https://developer.android.com/about/versions/17/changes/bg-audio
- [Direct] From API 31 an app may start a foreground service while it has a visible Activity — https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start
- [Direct] aapt2 for AGP 9.2.1 is `com.android.tools.build:aapt2:9.2.1-15009934`, one jar per system: osx SHA-256 `ece4bbeb8a9b89410943cd83a12446a93741d1a8a249873d830653bd84fb9d44`, linux SHA-256 `755f6727fb3f4cce5e319eac0f3618ed4b36b49a46d4bb2cbb6fa8e9175a54d6` — ran: downloaded both jars from Google Maven and hashed them, 2026-12-30
- [Direct] Media3 1.11.2 shows the media notification and enters the foreground only with a non-empty timeline, `playWhenReady` true and state `READY` or `BUFFERING` — `MediaNotificationManager.java:293-295`, `:377-379` at tag 1.11.2; the service default `DEFAULT_FOREGROUND_SERVICE_TIMEOUT_MS = 600_000`, with `setForegroundServiceTimeoutMs` and `pauseAllPlayersAndStopSelf` public — `MediaSessionService.java:186`, `:660`, `:715`
- [Direct] Media3 checks a session service with `queryIntentServices` on an intent limited to the service's own package (`serviceIntent.setPackage(...)`), so the app finds its unexported service — `SessionToken.java:514-523` at tag 1.11.2; the emulator criteria confirm it at run time
- [Direct] `apkanalyzer manifest print` prints `foregroundServiceType` as `0x2`; current `aapt2 dump badging` prints `minSdkVersion:'24'` — critique of 062fe0e, run with aapt2 37.0.0
- [Direct] `AudioTrack`: `getMinBufferSize` returns bytes; a blocking `write` may return a short count when another thread calls `pause` or `stop`; read `getTimestamp` about every 10 s to 60 s once stable; `getUnderrunCount` (API 24) counts underruns of the app-level buffer; `getRoutedDevice` (API 23) and routing listeners (API 24) — https://developer.android.com/reference/android/media/AudioTrack (read through a page summary, not verbatim)
- [Direct] `AudioDeviceInfo.TYPE_BUILTIN_SPEAKER` is 2 (API 23); `Service.getForegroundServiceType` is API 29; `ActivityManager.getRunningServices` still returns the caller's own services — https://developer.android.com/reference/android/media/AudioDeviceInfo, https://developer.android.com/reference/android/app/Service, https://developer.android.com/reference/android/app/ActivityManager
- [Direct] On Android 17, an app silenced by background audio hardening fails without an exception, and `adb shell dumpsys audio` shows an entry prefixed `AudioHardening` with the package name — https://developer.android.com/about/versions/17/changes/bg-audio
- [Direct] `/proc/uptime` uses the boot-time clock, which counts suspend, with 10 ms resolution — Linux `fs/proc/uptime.c` (`ktime_get_boottime_ts64`); on macOS, `CLOCK_MONOTONIC_RAW` keeps counting while the Mac sleeps (`man clock_gettime`: `CLOCK_UPTIME_RAW` is "the same as `CLOCK_MONOTONIC_RAW`, but does not increment while the system is asleep"), and Python exposes it as `time.CLOCK_MONOTONIC_RAW` — ran: `man clock_gettime`, `python3 -c 'import time; time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)'`
- [Direct] Shell commands used by the trial exist in AOSP main: `svc wifi` and `svc bluetooth` translate to `cmd wifi set-wifi-enabled` and `cmd bluetooth_manager` (`frameworks/base/cmds/svc/svc.sh:3-48`); `cmd connectivity airplane-mode [enable|disable]` (`packages/modules/Connectivity`, `ConnectivityService.java:12762`); `cmd notification set_dnd [on|none|priority|alarms|all|off]` (`NotificationShellCmd.java`); `locksettings set-pin` and `clear --old` (`LockSettingsShellCommand.java`); `Settings.Global.ZEN_MODE_OFF`, `_IMPORTANT_INTERRUPTIONS`, `_NO_INTERRUPTIONS` and `_ALARMS` are 0 to 3 (`Settings.java:17316-17325`); emulator console `power ac on|off` and `power status charging|discharging` — https://developer.android.com/studio/run/emulator-console. The Android version that added each command was not checked, so every phone command in trial.md has an on-screen fallback
- [Direct] Gradle 9.4.1's dependency verification schema (`dependency-verification-1.3.xsd` in the Gradle distribution) has `verify-metadata` and `verify-signatures` under `configuration` and no `verify-checksums` element, so the criteria check `<verify-metadata>true</verify-metadata>`, which `--write-verification-metadata` writes — ran: read the schema from the Gradle 9.4.1 distribution jar, 2026-12-30
- [Direct] `adb shell wm dismiss-keyguard` exists in AOSP main (`WindowManagerShellCommand.java`, the `dismiss-keyguard` command and its help line); `input keyevent KEYCODE_WAKEUP` turns the screen on — AOSP source read, 2026-12-30
- [Unknown] Which Kotlin standard library does the app resolve? — searched: POMs only (2.2.10 at most); needs Gradle (task 1.1)
- [Unknown] Does R8 fit in the 1 GB Gradle heap of `probe/gradle.properties`? — searched: not run; task 1.1 stops and reports if not
- [Unknown] Do the emulator's `power ac off` and `KEYCODE_SLEEP` produce the `power` and `screen` records, does the AVD's swipe keyguard lock on screen off, and does `wm dismiss-keyguard` clear it on the API 37 image without a PIN? — searched: not run (no SDK, emulator or AVD on the author's machine); the emulator criteria and the rehearsal show it, and the fixture harness only simulates it
- [Unknown] The round trip of `adb shell cat /proc/uptime` on the Owner's phone, whether the phone wakes its screen on unplug, and whether adb answers while it is locked — searched: not run; the 2-minute unplug check of trial.md 3.1 shows it
- [Unknown] Which phone and Android version will the early check run on? — searched: plan O7 (open, Q8)

## Execution Flow
1. **Entry**: `probe/app/.../ProbeActivity.kt` (Play tapped) or `probe/engine/.../command/ProbeCommandReceiver.kt:onReceive` (adb broadcast, `DUMP` only): the request reaches `ProbeController` on the main thread.
2. **Step**: `session/ProbeController.kt`: refuses Play when no Activity is visible or the last loop has not ended; sends Play to the `MediaController`.
3. **Step**: `session/ProbeSessionService.kt` and `session/ProbePlayer.kt`: the player reports `STATE_READY` with `playWhenReady`, Media3 runs the service in the foreground with type `mediaPlayback`, and `RenderSession` starts a render thread with a new `Mixer` and a new `CommandQueue` that holds the preset.
4. **Step**: `render/RenderLoop.kt`: the render thread creates the `AudioTrack`; per 480-frame block, it drains the queue into the core `Mixer`, renders, writes to `AudioTrackSink` (blocking) and records render kinds into `RenderEventRing`; on Stop it leaves the loop, releases the track and posts "ended".
5. **Step**: `instrument/LoggerThread.kt`: every second and on lifecycle events, it drains the render ring and the main event queue, adds its own samples by elapsed time (underruns and state every second, timestamps every 10 s, device at start and every 60 s) and writes each batch at once to `files/probe-runs/<run id>.jsonl` through the allowlist.
6. **Exit**: `export/ProbeExportProvider.kt`: `adb shell content query` reads the status row; `adb shell content read` reads `run/<run id>`, also after Stop or a force-stop.

## Affected Files
| File | Why |
|------|-----|
| `probe/build.gradle.kts` (new) | Shared plugin classloader for Kotlin JVM and AGP |
| `probe/settings.gradle.kts`, `probe/settings-gradle.lockfile` | `google()`, new modules |
| `probe/gradle/libs.versions.toml` | AGP, Media3 |
| `probe/gradle.properties`, `probe/.gitignore` | AndroidX; `local.properties` ignored |
| `probe/gradle/verification-metadata.xml` (new) | Artifact checksums |
| `probe/engine/**` (new) | AAR |
| `probe/app/**` (new) | APK |
| `probe/scripts/check_apk_manifest.py` (new) | Manifest check that CI runs |
| `.github/workflows/probe-android.yml` (new) | CI job `probe-android`, no publishing step |
| `.dev/changes/probe-signal-core/plan.md` | Section 2: change 2 row and new row 2b (after change 1 merges) |
| `.dev/project.md`, `.orpus/protocol/process-contract.md` | Probe-only Android build gate |

## Conventions to Follow
- Branch and titles `type(scope): summary`, checked with `node .github/pr-naming/standard.cjs check` — `.dev/project.md` (Git)
- Actions pinned to a commit on their current major, least permissions — lead decision Q12, change 1 blueprint "CI workflow layout"
- Probe code under package `quietnook.probe.*`; probe values in one declared config tested against the blueprint table — `.dev/changes/probe-signal-core/blueprint.md:154-173`
- Evidence boundary header in every test file — `.dev/changes/probe-signal-core/tasks.md:316`
- English prose, bilingual UI strings, relative links — `AGENTS.md:3`

## Tests Covering the Flow
- None for Android yet. Change 1's 24 core tests cover the `Mixer` on one thread — `.dev/changes/probe-signal-core/tasks.md:321-324`
