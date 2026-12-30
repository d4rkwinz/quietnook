# Architecture Blueprint: probe-audio-service

## Design Summary
An Android library `probe/engine` (the AAR) plays the change 1 `Mixer` on a dedicated `AudioTrack` render thread, takes commands through a lock-free single-producer ring, runs inside a Media3 `MediaSessionService` in the foreground, records instruments into a preallocated ring drained by a logger thread, and exports the log through a `DUMP`-protected provider. A bare Compose Activity in `probe/app` (the APK) drives it. CI builds both and keeps them as one artifact per PR head, so the tester and the Owner's phone use the same file. Plan: [change 1 plan](../probe-signal-core/plan.md), row 2 and the early device check.

## File Blueprint

### Files to CREATE
| File | Purpose | Phase |
|------|---------|-------|
| `probe/build.gradle.kts` | Root build: every plugin declared once with `apply false` (Kotlin JVM, AGP library and application, Compose compiler), so all modules share one plugin classloader | 1 |
| `probe/gradle/verification-metadata.xml` | SHA-256 of every artifact the build downloads, plugins included (promised in change 1, Q4) | 1 |
| `probe/engine/build.gradle.kts`, `probe/engine/gradle.lockfile`, `probe/engine/consumer-rules.pro` | Android library, namespace `quietnook.probe.engine`; `api(project(":core"))`, Media3 session and common 1.11.2; unit tests with `-XX:-DoEscapeAnalysis`; strict locking | 1 |
| `probe/app/build.gradle.kts`, `probe/app/gradle.lockfile`, `probe/app/proguard-rules.pro` | Android application, namespace `quietnook.probe.app`, application ID `quietnook.internal.probe.nativeshell`; `implementation(project(":engine"))`, Compose BOM 2026.09.00, activity-compose 1.13.1; release minified, not debuggable, signed with the debug key; strict locking | 1 |
| `probe/engine/src/main/kotlin/quietnook/probe/engine/ProbeAudioConfig.kt` | Declared audio values (table below) | 2 |
| `.../engine/command/Command.kt`, `CommandQueue.kt`, `CommandValidator.kt` | Opcodes; SPSC ring; validation before the ring | 2 |
| `.../engine/render/AudioSink.kt`, `MixTarget.kt`, `RenderLoop.kt` | Pure Kotlin loop over a sink interface and a mixer port, so it runs in JVM tests | 2 |
| `.../engine/instrument/EventKind.kt`, `EventRing.kt` | Fixed record kinds; SPSC ring of 4 096 records, drop and count when full | 2 |
| `.../engine/export/ExportSchema.kt`, `ExportWriter.kt`, `DeviceHeader.kt` | Allowlist schema `quietnook.probe.export/1`; JSON lines writer that refuses other kinds and fields | 2 |
| `.../engine/render/AudioTrackSink.kt`, `RenderThread.kt`, `CoreMixTarget.kt` | `AudioTrack` sink; thread at `THREAD_PRIORITY_AUDIO`; adapter to the core `Mixer` | 3 |
| `.../engine/instrument/LoggerThread.kt`, `DeviceSampler.kt`, `ExitReasons.kt` | Drains the ring every 1 s and on lifecycle events to `files/probe-runs/<run id>.jsonl`; battery, PSS, GC every 60 s; previous exit reason on API 30+ | 3 |
| `.../engine/session/ProbePlayer.kt`, `ProbeSessionService.kt`, `ProbeController.kt`, `Visibility.kt` | `SimpleBasePlayer`; `MediaSessionService`; main-thread facade used by the screen and the receiver; visible-Activity counter | 3 |
| `.../engine/command/ProbeCommandReceiver.kt`, `.../engine/export/ProbeExportProvider.kt` | adb commands; status query and export read | 3 |
| `probe/engine/src/main/AndroidManifest.xml` | Permissions, service, receiver, provider (table below) | 3 |
| `probe/app/src/main/AndroidManifest.xml` | Activity, application flags, `tools:node="remove"` entries | 4 |
| `probe/app/src/main/kotlin/quietnook/probe/app/ProbeActivity.kt`, `ProbeScreen.kt` | Bare Compose screen, no animation | 4 |
| `probe/app/src/main/res/values/strings.xml`, `values-vi/strings.xml`, `xml/data_extraction_rules.xml` | English and Vietnamese strings; backup and device transfer excluded | 4 |
| `probe/engine/src/test/kotlin/quietnook/probe/engine/*Test.kt` | 16 tests in 6 files (Testing) | 2 |
| `.github/workflows/probe-android.yml` | CI job `probe-android` (layout below) | 5 |
| `.dev/changes/probe-audio-service/trial.md` | Emulator smoke setup and the early device trial procedure | 6 |

### Files to MODIFY
| File | Modifications | Phase |
|------|---------------|-------|
| `probe/settings.gradle.kts` | `google()` in plugin and dependency repositories; `include(":engine", ":app")`. Change 1's file | 1 |
| `probe/settings-gradle.lockfile` | Regenerated | 1 |
| `probe/gradle/libs.versions.toml` | `agp`, `media3`, `compose-bom`, `activity-compose`; plugin aliases for AGP and the Compose compiler. Change 1's file | 1 |
| `probe/gradle.properties` | `android.useAndroidX=true` | 1 |
| `probe/.gitignore` | `local.properties`, which holds a machine path | 1 |
| `.dev/project.md` | Probe-only Build Commands row for the Android build and the engine tests; stack stays undecided | 6 |
| `.orpus/protocol/process-contract.md` | Same probe-only gate (owner-review by its own text) | 6 |

`probe/core` is not edited. The plan file of change 1 is not edited; the Compose BOM it left open is chosen here.

## Versions

Read 2026-12-30 from Google Maven metadata, POMs and AAR metadata (`ran:` the scripts recorded in [analysis](analysis.md)).

| Item | Pin | Evidence | Note |
|---|---|---|---|
| Gradle, JDK, Kotlin | 9.4.1, 17, 2.2.10 | Change 1 pins; [AGP 9.2 notes](https://developer.android.com/build/releases/agp-9-2-0-release-notes) | Unchanged |
| AGP | 9.2.1 | [POM](https://dl.google.com/android/maven2/com/android/tools/build/gradle/9.2.1/gradle-9.2.1.pom) | Newest stable is 9.5.3; held at 9.2.1 for the Expo SDK 58 pairing (plan, rule 2) |
| compileSdk, build tools | 37 (37.0), 37.0.0 | Plan section 3; AGP 9.2 maximum 37.0 | |
| targetSdk, minSdk | 36, 24 | Plan L3, L4 | |
| Media3 session, common | 1.11.2 | [metadata](https://dl.google.com/android/maven2/androidx/media3/media3-session/maven-metadata.xml) (newest stable; 1.12.0 is at rc02); [POM](https://dl.google.com/android/maven2/androidx/media3/media3-session/1.11.2/media3-session-1.11.2.pom): kotlin-stdlib 2.2.10; [AAR](https://dl.google.com/android/maven2/androidx/media3/media3-session/1.11.2/media3-session-1.11.2.aar): minSdk 23, minCompileSdk 36 | |
| Compose BOM | 2026.09.00 (ui and foundation 1.12.1, material3 1.4.0) | [BOM POM](https://dl.google.com/android/maven2/androidx/compose/compose-bom/2026.09.00/compose-bom-2026.09.00.pom); [ui-android 1.12.1 AAR](https://dl.google.com/android/maven2/androidx/compose/ui/ui-android/1.12.1/ui-android-1.12.1.aar): minCompileSdk 37, minor 0, AGP 9.1.0+, kotlin-stdlib 2.1.20; [material3-android 1.4.0 AAR](https://dl.google.com/android/maven2/androidx/compose/material3/material3-android/1.4.0/material3-android-1.4.0.aar): minCompileSdk 35 | The newest BOM that fits. 2026.11.01 and 2026.12.00 bring ui 1.13.x, whose [AAR](https://dl.google.com/android/maven2/androidx/compose/ui/ui-android/1.13.0/ui-android-1.13.0.aar) needs compileSdk 37 minor 1, above the AGP 9.2.1 maximum of 37.0 |
| activity-compose | 1.13.1 | [POM](https://dl.google.com/android/maven2/androidx/activity/activity-compose/1.13.1/activity-compose-1.13.1.pom): kotlin-stdlib 2.1.20; AAR minCompileSdk 36, AGP 8.9.1+ | |
| Compose compiler plugin | `org.jetbrains.kotlin.plugin.compose` 2.2.10 | Same version as Kotlin | |
| CI actions | `actions/checkout@v4`, `actions/setup-java@v4`, `actions/upload-artifact@v4`, `gradle/actions/wrapper-validation@e8fca55a592a1b6a1217db26eec54c8faaf5aceb` | Repository convention: first-party by major tag, third-party by commit (`.github/workflows/pr-naming.yml`, change 1) | Newer majors exist (checkout v7.0.1, setup-java v6.3.0, upload-artifact v7.0.2) |
| Probe AVD | `system-images;android-37.0;google_apis;arm64-v8a` | [sys-img index](https://dl.google.com/android/repository/sys-img/google_apis/sys-img2-3.xml), stable channel | Emulator criteria only |

Unverified until task 1.1 runs Gradle: the Kotlin standard library that the app resolves (expected 2.2.x), and whether AGP 9.2.1 built-in Kotlin plus the Compose compiler plugin configure cleanly beside change 1's Kotlin JVM plugin.

Plain Views would avoid about 40 Compose and AndroidX artifacts. Compose is kept because the lead settled the native toolkit as Compose (plan L5) and the M0 remount driver swaps Compose content (plan rule 7); this Activity becomes the native shell that later changes extend.

## Manifest

### Declared by this change

| Entry | Where | Reason |
|---|---|---|
| `uses-permission android.permission.FOREGROUND_SERVICE` | engine | Required to call `startForeground` (API 28+) |
| `uses-permission android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK` | engine | Required for service type `mediaPlayback` (API 34+); no runtime prerequisite ([service types](https://developer.android.com/develop/background-work/services/fgs/service-types)) |
| `service quietnook.probe.engine.session.ProbeSessionService`, `exported="false"`, `foregroundServiceType="mediaPlayback"`, one intent filter `androidx.media3.session.MediaSessionService` | engine | Media3 resolves a `SessionToken` for the app's own `MediaController` through that action. Not exported: only the app binds it, and system UI, lock screen and Bluetooth reach the platform session through its token. No `android.media.browse.MediaBrowserService` action and no `MEDIA_BUTTON` receiver, so there is no playback resumption after boot, which QN-02.h forbids before a visible action |
| `receiver quietnook.probe.engine.command.ProbeCommandReceiver`, `exported="true"`, `permission="android.permission.DUMP"`, no intent filter | engine | adb commands (plan L7). Only the shell holds `DUMP`; explicit component broadcasts only |
| `provider quietnook.probe.engine.export.ProbeExportProvider`, authority `${applicationId}.probe`, `exported="true"`, `permission="android.permission.DUMP"`, `grantUriPermissions="false"` | engine | Status query and export read by `adb shell content`, also when the service is stopped (plan L8) |
| `activity quietnook.probe.app.ProbeActivity`, `exported="true"`, `MAIN` and `LAUNCHER` | app | The Owner opens it; adb starts it with `am start` |
| `application allowBackup="false"`, `dataExtractionRules="@xml/data_extraction_rules"` (exclude all from cloud backup and device transfer), label `@string/app_name`, platform theme, no icon file | app | Disable backup (DATA_MODEL); no image file enters the repository |
| `uses-permission android.permission.ACCESS_NETWORK_STATE tools:node="remove"` | app | Media3 common 1.11.2 adds it; the probe uses no network |
| `activity androidx.media3.session.BluetoothValidationActivity tools:node="remove"` | app | Media3 session 1.11.2 adds it, exported and protected by `BLUETOOTH_PRIVILEGED`; the probe serves no Bluetooth media URIs (Open Question Q4) |

### Merged from libraries and kept

| Entry | From | Reason kept |
|---|---|---|
| `permission` and `uses-permission ${applicationId}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`, protection `signature` | AndroidX Core 1.18.0 | Used by `ContextCompat.registerReceiver` with not-exported on API < 33; grants nothing to other apps |
| `receiver androidx.profileinstaller.ProfileInstallReceiver`, exported, `permission="android.permission.DUMP"` | ProfileInstaller 1.4.0 | Installs baseline profiles; the Expo build carries it too |
| `provider androidx.startup.InitializationProvider`, not exported | ProfileInstaller, Emoji2, Lifecycle | Library start-up |

### Not declared
`INTERNET`, `ACCESS_NETWORK_STATE`, `WAKE_LOCK` (Q2), `POST_NOTIFICATIONS` (media session notifications are exempt: [notification permission](https://developer.android.com/develop/ui/views/notifications/notification-permission)), `RECEIVE_BOOT_COMPLETED`, `BLUETOOTH_CONNECT` (route names and addresses are never read), `READ_PHONE_STATE`, `MODIFY_AUDIO_SETTINGS`. No `profileable`, no `debuggable`, no `usesCleartextTraffic`, no native code.

## Data Model and Interface Changes

### Core API used (change 1 blueprint)
`Mixer(profile)`, `setLevel(slot, level)`, `switchRoom(room)`, `setMuted(muted)`, `render(out, frames)`, read-only `activeBusCount`, `busesStarted`, `framesRendered`, `cutFades`; `RoomId.PORCH_STANDIN`, `CAFE_STANDIN`. One thread calls them: the render thread. Chirps are not scheduled in this change.

### Declared audio values (`ProbeAudioConfig`)
Probe values, not product values.

| Value | Setting |
|---|---|
| Format | 48 000 Hz, mono, `ENCODING_PCM_FLOAT`, streaming `AudioTrack` |
| Block | 480 frames (from `ProbeProfile`), `WRITE_BLOCKING` |
| Buffer | `max(getMinBufferSize, 9 600 frames)` (200 ms) |
| Attributes | `USAGE_MEDIA`, `CONTENT_TYPE_MUSIC`; performance mode not set |
| Thread | `THREAD_PRIORITY_AUDIO` |
| Command queue | 256 records of 5 longs: opcode, argument a, argument b, intent ID, received time |
| Event ring | 4 096 records of 4 longs: kind, time, value a, value b |
| Sample intervals | Underruns, render stats and levels 1 s; `getTimestamp` 5 s; device samples 60 s |
| Trial preset | Porch stand-in, bed on, levels [64, 38, 33, 12, 47] (the illustrative R vector of DATA_MODEL, Q1), not muted |

### Status row (`content://${applicationId}.probe/status`)
One row: `state` (idle, playing, stopped), `run_id`, `pid`, `elapsed_ns` (`elapsedRealtimeNanos` at the query), `run_elapsed_ns`, `frames_rendered`, `underruns`, `short_writes`, `active_buses`, `fgs_type` (from `Service.getForegroundServiceType`, API 29+, else -1), `events_dropped`, `commands_refused`.

### Export (`content://${applicationId}.probe/run/<run id>`)
A run is one process lifetime: the engine starts it with a random run ID when it first starts in a process (the provider's `onCreate` at the latest), and writes one file `files/probe-runs/<run id>.jsonl`. The status row names the current run ID, so a run that ended (Stop, force-stop, process death) is read from a new process by its ID. Only IDs that match `[0-9a-f]{32}` and name an existing file are served. JSON lines. The first line is the header `{"schema":"quietnook.probe.export/1","run_id":…,"shell":"native","engine":…,"source":…}`, the second the `device` record. Each later line is `{"k":<kind>,"t":<ns since run start>,…}` with only the fields its kind allows:

| Kind | Fields |
|---|---|
| `device` | `manufacturer`, `model`, `release`, `sdk`, `build_id`, `security_patch` |
| `prev_exit` | `reason`, `status`, `importance` (API 30+; no timestamp, no description) |
| `service` | `state` (created, foreground, background, destroyed), `fgs_type` |
| `command` | `op`, `a`, `b`, `intent_id`, `t_received`, `t_applied` |
| `command_refused` | `op`, `reason` (invalid, queue_full, not_visible) |
| `play_refused_background` | none |
| `underrun_sample` | `count`, `delta` |
| `write_short` | `requested`, `written` |
| `timestamp` | `frame_position`, `ts_ns` |
| `render_stats` | `frames`, `cpu_ns`, `wall_ns`, `worst_block_ns`, `peak_dbfs`, `rms_dbfs`, `active_buses`, `buses_started` |
| `device_sample` | `battery_pct`, `charge_uah`, `temp_dc`, `plugged`, `pss_kb`, `gc_count`, `gc_bytes` |
| `screen` | `on` |
| `power` | `connected` |
| `events_dropped` | `count` |

Commands: actions `quietnook.probe.action.PLAY`, `STOP`, `SET_LEVEL` (int extras `slot`, `level`), `SWITCH_ROOM` (string extra `room`: `porch` or `cafe`), `SET_MUTED` (boolean extra `muted`); optional long extra `intent_id`.

## Errors and Edge Cases
- Play while no Activity is visible: refused before any service start, event `play_refused_background`, status stays stopped. This avoids `ForegroundServiceStartNotAllowedException` (API 31+) and the Android 17 rule that audio needs a visible Activity or a foreground service.
- Command ring full: `offer` returns false, `command_refused` with `queue_full`; the main thread never waits.
- Invalid level, slot or room: refused by `CommandValidator` with `command_refused` `invalid`; the ring and the render thread never see it.
- A second producer thread: `IllegalStateException`; all producers post to the main thread first.
- Short write: counted, logged, remainder written before the next block.
- `AudioTrack` write error (negative return): logged as `write_short` with `written` < 0, the loop stops, the player goes to idle with an error state shown on screen; no automatic retry in this change (retry is change 4).
- Event ring full: record dropped, `events_dropped` counted and logged by the logger thread.
- Logger file write fails: logged to logcat with the probe tag; playback continues.
- Service destroyed or process stopped: the last flushed log stays in app-private storage; the provider reads it in a new process. A run that ends without a `service destroyed` record is reported as ended unexpectedly.
- Previous exit reason on API < 30: not recorded; the trial reads survival from run ID, PID and the log only.
- Notification permission denied: the media notification is exempt; the service still runs in the foreground.
- Stop while stopped, or Play while playing: no effect, recorded as a command.
- Export while a run writes: the provider flushes the logger first, then opens the file read-only.

## Testing
JVM tests in `probe/engine/src/test/kotlin/quietnook/probe/engine/`, run by `cd probe && ./gradlew :engine:testDebugUnitTest` on JDK 17 with `-XX:-DoEscapeAnalysis` and no `isReturnDefaultValues`. They exercise pure Kotlin classes only; Android classes (`AudioTrackSink`, the service, the provider) are checked on the emulator and the phone.

| File | Tests |
|---|---|
| `CommandQueueTest.kt` | `twoThreadsDeliverEveryCommandOnceInOrder` (1 000 000 commands, producer and consumer threads, fields derived from the sequence number, timeout 60 s), `fullQueueRefusesWithoutBlocking`, `secondProducerThreadIsRefused`, `drainAllocatesNothing` |
| `CommandValidationTest.kt` | `invalidLevelSlotOrRoomNeverReachesQueue` |
| `RenderLoopTest.kt` | `commandsApplyOnlyBetweenBlocks` (a fake sink that offers a command from inside `write`), `shortWriteIsCountedAndCompleted`, `underrunDeltaIsRecordedEverySecond` (fake counts 0, 0, 3), `steadyStateLoopAllocatesNothing` (10 s of blocks with the real core `Mixer`; first asserts the escape-analysis flag) |
| `EventRingTest.kt` | `fullRingDropsAndCountsWithoutBlocking`, `recordsArriveInOrderAcrossThreads` |
| `ExportSchemaTest.kt` | `fieldOutsideAllowlistIsRefused`, `deviceHeaderHoldsOnlyAllowlistedFields`, `simulatedRunExportHasNoPersonalDataPatterns`, `timesAreOffsetsFromRunStart` |
| `AudioConfigTest.kt` | `declaredAudioValuesMatchBlueprint` |

Emulator, on the dedicated probe AVD with the APK from CI: play with the Activity visible, foreground service, rendering continues with the screen off for 60 s, stop, force-stop, export readable; Play refused in the background. Phone: the early device trial in [trial.md](trial.md), outside the merge criteria.

## CI workflow layout
`.github/workflows/probe-android.yml`, read by criterion `ci-workflow-shape`. Trigger `pull_request` with `paths` `probe/**` and `.github/workflows/probe-android.yml`; no `push`. `permissions: contents: read`, nothing else. Job key `probe-android:` at two spaces, `runs-on: ubuntu-latest`, `timeout-minutes: 45`. No `if:`, no `continue-on-error:`, no `secrets.` reference. Steps in order:
1. `actions/checkout@v4` with `ref: ${{ github.event.pull_request.head.sha }}` and `persist-credentials: false`, so the APK is built from the head, not the merge commit.
2. `gradle/actions/wrapper-validation@e8fca55a592a1b6a1217db26eec54c8faaf5aceb`.
3. `actions/setup-java@v4` with `distribution: temurin`, `java-version: '17'`.
4. `run:` the runner's `sdkmanager` installs `platforms;android-37.0` and `build-tools;37.0.0`.
5. `run: cd probe && ./gradlew --no-daemon :core:test :engine:testDebugUnitTest :engine:assembleRelease :app:assembleRelease -Pprobe.sourceRevision="$HEAD_SHA"` with `HEAD_SHA` set from the head SHA in `env:`.
6. `run:` the manifest check, `apkanalyzer manifest print` through the same Python check as criterion `apk-manifest-exact`.
7. `run:` copies `probe-app-release.apk`, `probe-engine-release.aar`, `probe-core.jar` into `dist/` and writes `dist/SHA256SUMS` with `sha256sum`.
8. `actions/upload-artifact@v4` with `name: probe-android-${{ github.event.pull_request.head.sha }}`, `path: dist/`, `if-no-files-found: error`, `retention-days: 30`.

Signing: the release build type uses `signingConfigs.getByName("debug")`. AGP creates the debug keystore on the runner during the build; it is never committed, cached, uploaded or read from a secret, so each CI run signs with a fresh debug key and an installed probe must be uninstalled before another build is installed.

## Implementation Phases

### Phase 1: Toolchain
**Tasks**:
- [ ] 1.1 Root build, settings, catalog, properties, `.gitignore`, engine and app build files, lockfiles, verification metadata

**Completion Criteria**: `versions-pinned`, `release-signing-debug-only`, `lock-and-verification-refuse-drift` pass; `:app:assembleRelease` builds. If AGP 9.2.1 and Compose BOM 2026.09.00 do not configure, or the resolved Kotlin standard library is not 2.2.x, stop and report to the lead.

### Phase 2: Pure Kotlin engine parts
**Tasks**:
- [ ] 2.1 `ProbeAudioConfig` · Test: `AudioConfigTest.kt`
- [ ] 2.2 Commands, queue, validator · Test: `CommandQueueTest.kt`, `CommandValidationTest.kt`
- [ ] 2.3 Event ring · Test: `EventRingTest.kt`
- [ ] 2.4 Render loop and mixer port · Test: `RenderLoopTest.kt`
- [ ] 2.5 Export schema and writer · Test: `ExportSchemaTest.kt`

**Completion Criteria**: `engine-jvm-tests-pass`, `engine-test-headers`.

### Phase 3: Android engine
**Tasks**:
- [ ] 3.1 `AudioTrackSink`, `RenderThread`, `CoreMixTarget`
- [ ] 3.2 Logger thread, device sampler, exit reasons
- [ ] 3.3 Player, session service, controller, visibility, receiver, provider, engine manifest

**Completion Criteria**: release AAR builds; `no-network-code` passes.

### Phase 4: Activity
**Tasks**:
- [ ] 4.1 Activity, screen, strings, data extraction rules, app manifest

**Completion Criteria**: `strings-bilingual`; `apk-manifest-exact` on a local build.

### Phase 5: CI
**Tasks**:
- [ ] 5.1 `.github/workflows/probe-android.yml`

**Completion Criteria**: `ci-workflow-shape`; job green on the PR head; `apk-artifact-for-head`, `apk-manifest-exact`.

### Phase 6: Emulator, trial document, docs
**Tasks**:
- [ ] 6.1 Run the emulator criteria on the probe AVD with the CI APK
- [ ] 6.2 Finish `trial.md` with what 6.1 confirmed (status output form, `dumpsys` lines)
- [ ] 6.3 Probe-only commands in `.dev/project.md` and the process contract; privacy and media checks

**Completion Criteria**: `emu-play-locked-smoke`, `emu-play-refused-in-background`, `probe-android-command-documented`, `no-media-files`, `no-personal-data`.

## Risks and Mitigations
| Risk | Mitigation |
|------|------------|
| Change 1 is still being coded; its `Mixer` API may move | This change uses only the API in change 1's blueprint behind `MixTarget`; the branch merges main after change 1 merges, and the criteria require change 1 on main |
| Editing change 1's settings and catalog makes change 1's `no-android-dependency` check fail on this branch | That check belongs to change 1's contract; this contract checks that `probe/core` has no Android dependency and is unchanged (Q11) |
| The non-exported session service breaks `SessionToken` resolution or the media notification | Emulator smoke plays through the same path; if it fails, a new rev exports the service with the media3 action only (Q3) |
| Underruns or a killed process when locked, because no wake lock is held | That is what the trial measures; a fix lands in a later change with the trial's evidence (Q2) |
| The phone's vendor kills the service | Recorded as a fail of survival; the plan's stop rule applies |
| `apkanalyzer` prints `foregroundServiceType` in another form | The check accepts `mediaPlayback`, `2` and `0x2`; task 4.1 confirms the form |
| The ubuntu runner lacks `sdkmanager` or accepted licences | Task 5.1 reports it; then a commit-pinned `android-actions/setup-android` is proposed in a new rev (Q13) |
| Emulator audio differs from a phone | Emulator results are smoke only, never device evidence |
| A planted personal-data string in `ExportSchemaTest` trips `no-personal-data` | Build planted strings by concatenation in the test |

## Open Questions
See [proposal](proposal.md), Open Questions.
