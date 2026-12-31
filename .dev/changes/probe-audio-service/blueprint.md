# Architecture Blueprint: probe-audio-service

Revised 2026-12-30 after the critique of 062fe0e (`.team/critiques/probe-audio-service.md` in the main checkout) and the lead's decisions.

## Design Summary
An Android library `probe/engine` (the AAR) plays the change 1 `Mixer` on a dedicated `AudioTrack` render thread inside a Media3 `MediaSessionService`. It takes commands through a lock-free single-producer, single-consumer ring and records instruments from three single-writer sources: a render ring, a main-thread queue and the logger's own samples. The logger drains them into a file, which a `DUMP`-protected provider exports. A platform `Activity` built with plain Views (`probe/app`, the APK) offers Play, Stop and a status line for one fixed preset. CI builds and checks both and prints their SHA-256; it publishes nothing (Owner decision, 2026-12-30). The tester builds the APK once per head, and the emulator criteria, the rehearsal and the phone use that one file. Plan: [change 1 plan](../probe-signal-core/plan.md), row 2 and the early device check; the plan edit this change asks for is under "Plan update".

## File Blueprint

### Files to CREATE
| File | Purpose | Phase |
|------|---------|-------|
| `probe/build.gradle.kts` | Root build: Kotlin JVM, AGP library and AGP application plugins declared once with `apply false`, so all modules share one plugin classloader | 1 |
| `probe/gradle/verification-metadata.xml` | SHA-256 of every downloaded artifact, plugins included, with both `aapt2-9.2.1-15009934-osx.jar` and `aapt2-9.2.1-15009934-linux.jar`; `<verify-metadata>true</verify-metadata>` as Gradle writes it, and no `verify-checksums` element, which Gradle 9.4.1's schema does not have | 1 |
| `probe/engine/build.gradle.kts`, `gradle.lockfile`, `consumer-rules.pro` | Android library, namespace `quietnook.probe.engine`; `api(project(":core"))`, Media3 session and common 1.11.2; unit tests with `jvmArgs("-XX:-DoEscapeAnalysis", "-XX:TieredStopAtLevel=1")` on one line; strict locking | 1 |
| `probe/app/build.gradle.kts`, `gradle.lockfile`, `proguard-rules.pro` | Android application, namespace `quietnook.probe.app`, ID `quietnook.internal.probe.nativeshell`; `implementation(project(":engine"))` only; release minified, not debuggable, debug-signed; strict locking | 1 |
| `probe/engine/src/main/kotlin/quietnook/probe/engine/ProbeAudioConfig.kt` | Declared audio values and the trial preset | 2 |
| `.../engine/command/Command.kt`, `CommandQueue.kt`, `CommandValidator.kt` | Opcodes; SPSC ring with recorded producer and consumer threads; validation before the ring | 2 |
| `.../engine/instrument/EventKind.kt`, `RenderEventRing.kt`, `MainEventQueue.kt` | Kinds per source; render-only SPSC ring of 10-long records; locked queue for main-thread events | 2 |
| `.../engine/render/AudioSink.kt`, `MixTarget.kt`, `RenderLoop.kt`, `RenderSession.kt` | Pure Kotlin loop over a sink and a mixer port; lifecycle of one loop per Play (start, stop flag, ended callback), runnable in JVM tests | 2 |
| `.../engine/instrument/PeriodicSampler.kt` | Logger-thread sampling by elapsed time: underruns 1 s, state 1 s, timestamps 10 s, device at run start and every 60 s, over interfaces | 2 |
| `.../engine/export/ExportSchema.kt`, `ExportWriter.kt`, `DeviceHeader.kt`, `RunId.kt` | Allowlist schema `quietnook.probe.export/1`; JSON lines writer; six device fields; run ID creation and validation | 2 |
| `.../engine/render/AudioTrackSink.kt`, `RenderThread.kt`, `CoreMixTarget.kt` | `AudioTrack` sink created, written and released on the render thread; thread at `THREAD_PRIORITY_AUDIO`; adapter to the core `Mixer` | 3 |
| `.../engine/instrument/LoggerThread.kt`, `AndroidProbes.kt`, `ExitReasons.kt` | Drains and writes each batch at once; the Android readings behind the sampler interfaces; previous exit reason on API 30+ | 3 |
| `.../engine/session/ProbePlayer.kt`, `ProbeSessionService.kt`, `ProbeController.kt`, `Visibility.kt` | `SimpleBasePlayer`; `MediaSessionService`; main-thread facade; visible-Activity counter | 3 |
| `.../engine/command/ProbeCommandReceiver.kt`, `.../engine/export/ProbeExportProvider.kt` | adb PLAY and STOP; status query and export read | 3 |
| `probe/engine/src/main/AndroidManifest.xml` | Permissions, service, receiver, provider (Manifest) | 3 |
| `probe/app/src/main/AndroidManifest.xml` | Activity, application flags, `tools:node="remove"` entries | 4 |
| `probe/app/src/main/kotlin/quietnook/probe/app/ProbeActivity.kt` | Platform `Activity`, Views built in code, no layout file | 4 |
| `probe/app/src/main/res/values/strings.xml`, `values-vi/strings.xml`, `xml/data_extraction_rules.xml` | English and Vietnamese strings; backup and device transfer excluded | 4 |
| `probe/scripts/check_apk_manifest.py` | The manifest check CI runs: `apkanalyzer manifest print <apk>`, or `--xml <file>` for a manifest already printed, then the same rules as criterion `apk-manifest-exact`; exit 1 on any difference | 5 |
| `probe/engine/src/test/kotlin/quietnook/probe/engine/*Test.kt` | 34 tests in 8 files (Testing) | 2 |
| `.github/workflows/probe-android.yml` | CI job `probe-android` (CI workflow layout) | 5 |
| `.dev/changes/probe-audio-service/trial_read.py` | Host sampler and result reader for the trial (trial.md, section 4): reads every judged value from the collected files, prints ten rows and a RUN line, exits 0, 1 or 2 | 6 |
| `.dev/changes/probe-audio-service/trial_read_test.py` | Standard library `unittest` cases for the reader on in-memory fixtures; loads the reader from its own folder with `importlib.util.spec_from_file_location`, since `python3 -I` leaves the script folder off `sys.path`, so a copied test tests the copied reader; at least 25 cases; exits non-zero when any case fails and prints `TRIAL READER CASES OK <n>`, n the number of cases run, only when all pass (criterion `trial-reader-cases`) | 6 |

### Files to MODIFY
| File | Modifications | Phase |
|------|---------------|-------|
| `probe/settings.gradle.kts`, `probe/settings-gradle.lockfile` | `google()` in plugin and dependency repositories; `include(":engine", ":app")`; lockfile regenerated. Change 1's file | 1 |
| `probe/gradle/libs.versions.toml` | `agp`, `media3`; plugin aliases for AGP library and application. Change 1's file | 1 |
| `probe/gradle.properties` | `android.useAndroidX=true` | 1 |
| `probe/.gitignore` | `local.properties`, which holds a machine path | 1 |
| `.dev/project.md` | Probe-only Build Commands row for the engine tests and both release builds; stack stays undecided | 6 |
| `.orpus/protocol/process-contract.md` | Same probe-only gate (owner-review by its own text) | 6 |
| `.dev/changes/probe-signal-core/plan.md`, `.dev/changes/probe-signal-core/blueprint.md` | Section 2 of the plan as in "Plan update", and the one-line chirp correction of change 1's blueprint, once change 1 has merged; until then both files belong to change 1 | 6 |

`probe/core` is not edited.

## Plan update
Change 1's blueprint gets one correction (task 6.4, after change 1 merges): change 1's blueprint says chirps are scheduled "from the command side"; replace that with: "Every `Mixer` call, chirp scheduling included, happens on the render thread; other threads send commands through the ring." This matches change 1's own rule that all calls come from one thread.

Section 2 of the plan changes as follows (task 6.4). Row 2 keeps its branch and title. Its contract becomes: "AAR with `AudioTrack` render thread, lock-free command hand-off and its two-thread test, Media3 `MediaSessionService`, instruments, event log and private export; bare platform Activity with plain Views: Play, Stop and one fixed preset". A new row follows the early device check:

| # | Branch | PR title | Contract in one line | Checked where |
|---|---|---|---|---|
| 2b | `feat/probe-mix-controls` | `feat(probe): add the Compose probe screen with mix controls` | Compose probe screen (plan L5) in place of the Views screen: five level sliders, stand-in switch and mute, on screen and over adb, through the existing command ring; VI and EN strings | (a), (b) smoke |

It may run beside changes 3 and 4, and merges before change 5, whose screen must match it (rule 5). Section 3's Compose row changes to "BOM chosen in change 2b". The pair passes `node .github/pr-naming/standard.cjs check`.

## Versions

Read 2026-12-30 from Google Maven metadata, POMs and AAR metadata, GitHub and the runner image list (`ran:` lines in [analysis](analysis.md)).

| Item | Pin | Evidence | Note |
|---|---|---|---|
| Gradle, JDK, Kotlin | 9.4.1, 17, 2.2.10 | Change 1 pins; [AGP 9.2 notes](https://developer.android.com/build/releases/agp-9-2-0-release-notes) | Unchanged |
| AGP | 9.2.1 | [POM](https://dl.google.com/android/maven2/com/android/tools/build/gradle/9.2.1/gradle-9.2.1.pom) | Newest stable is 9.5.3; held at 9.2.1 for the Expo SDK 58 pairing (plan, rule 2) |
| aapt2 | 9.2.1-15009934 | [metadata](https://dl.google.com/android/maven2/com/android/tools/build/aapt2/maven-metadata.xml); osx jar SHA-256 `ece4bbeb8a9b89410943cd83a12446a93741d1a8a249873d830653bd84fb9d44`, linux jar `755f6727fb3f4cce5e319eac0f3618ed4b36b49a46d4bb2cbb6fa8e9175a54d6` (both downloaded and hashed) | Both go into the verification file (N7) |
| compileSdk, build tools | 37 (37.0), 37.0.0 | Plan section 3; AGP 9.2 maximum 37.0; on the CI image ([Ubuntu 24.04 list](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md): platform `android-37.0`, build tools 37.0.0) | |
| targetSdk, minSdk | 36, 24 | Plan L3, L4 | |
| Media3 session, common | 1.11.2 | [metadata](https://dl.google.com/android/maven2/androidx/media3/media3-session/maven-metadata.xml) (newest stable); [POM](https://dl.google.com/android/maven2/androidx/media3/media3-session/1.11.2/media3-session-1.11.2.pom): kotlin-stdlib 2.2.10; [AAR](https://dl.google.com/android/maven2/androidx/media3/media3-session/1.11.2/media3-session-1.11.2.aar): minSdk 23, minCompileSdk 36 | |
| Kotlin standard library resolved | 2.2.10 expected | Estimated from the POM graph of Media3 1.11.2 (36 modules); confirmed by Gradle in task 1.1 | |
| UI toolkit | Platform Views, no AndroidX in the app | Lead decision Q14 | Compose arrives with change 2b (plan L5); the BOM checked earlier (2026.09.00) is recorded there |
| CI actions | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1), `actions/setup-java@d1374f8ac74474200d16ef8ecee22c7ae7a51880` (v6.3.0), `gradle/actions/wrapper-validation@e8fca55a592a1b6a1217db26eec54c8faaf5aceb` (v6.5.0) | Tags read with `gh api`; checkout and setup-java declare `using: node24` | Current majors pinned to a commit (lead, Q12); v4 declares Node 20 |
| Probe AVD | `system-images;android-37.0;google_apis;arm64-v8a` | [sys-img index](https://dl.google.com/android/repository/sys-img/google_apis/sys-img2-3.xml), stable channel | Emulator criteria and the rehearsal |

Unverified until task 1.1 runs Gradle: whether AGP 9.2.1 with built-in Kotlin configures cleanly beside change 1's Kotlin JVM plugin, and whether R8 fits in the 1 GB Gradle heap of `probe/gradle.properties`. If R8 runs out of memory, stop and report to the lead; do not turn R8 off (N11).

## Manifest

### Declared by this change

| Entry | Where | Reason |
|---|---|---|
| `uses-permission android.permission.FOREGROUND_SERVICE` | engine | Required to call `startForeground` (API 28+) |
| `uses-permission android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK` | engine | Required for type `mediaPlayback` (API 34+); no runtime prerequisite ([service types](https://developer.android.com/develop/background-work/services/fgs/service-types)) |
| `service quietnook.probe.engine.session.ProbeSessionService`, `exported="false"`, `foregroundServiceType="mediaPlayback"`, one intent filter `androidx.media3.session.MediaSessionService` | engine | Media3 resolves a `SessionToken` through a query limited to the app's own package (critique, Q3); system controls use the platform token. No `MediaBrowserService` action and no `MEDIA_BUTTON` receiver: no playback resumption, which QN-02.h forbids before a visible action |
| `receiver quietnook.probe.engine.command.ProbeCommandReceiver`, `exported="true"`, `permission="android.permission.DUMP"`, no intent filter | engine | adb PLAY and STOP (plan L7) |
| `provider quietnook.probe.engine.export.ProbeExportProvider`, authority `${applicationId}.probe`, `exported="true"`, `permission="android.permission.DUMP"`, `grantUriPermissions="false"` | engine | Status and export over `adb shell content`, also when the service is stopped (plan L8) |
| `activity quietnook.probe.app.ProbeActivity`, `exported="true"`, `MAIN` and `LAUNCHER` | app | The Owner opens it; adb starts it with `am start` |
| `application allowBackup="false"`, `dataExtractionRules="@xml/data_extraction_rules"` (exclude all from cloud backup and device transfer), label `@string/app_name`, theme `@android:style/Theme.DeviceDefault`, no icon file | app | Disable backup (DATA_MODEL); no image file |
| `uses-permission android.permission.ACCESS_NETWORK_STATE tools:node="remove"` | app | Media3 common 1.11.2 adds it; the probe uses no network |
| `activity androidx.media3.session.BluetoothValidationActivity tools:node="remove"` | app | Media3 session 1.11.2 adds it, exported and protected by `BLUETOOTH_PRIVILEGED`; the probe serves no Bluetooth media URIs (Q4) |

`DUMP` has protection level `signature|privileged|development`: the adb shell holds it, and so can preinstalled privileged apps and apps granted it over adb. That is wider than "only adb", and acceptable because the export holds no personal data (N10).

### Merged from libraries and kept
Estimated from the POM graph of Media3 1.11.2 without Compose; task 1.1 confirms it on the built APK and stops if it differs.

| Entry | From | Reason kept |
|---|---|---|
| `permission` and `uses-permission ${applicationId}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`, protection `signature` | AndroidX Core 1.9.0 (Media3 session) | Used by `ContextCompat.registerReceiver` with not-exported on API < 33; grants nothing to other apps |
| `receiver androidx.profileinstaller.ProfileInstallReceiver`, exported, `permission="android.permission.DUMP"` | ProfileInstaller 1.3.1 (through Lifecycle) | Installs baseline profiles |
| `provider androidx.startup.InitializationProvider`, not exported | ProfileInstaller, Startup | Library start-up |

### Not declared
`INTERNET`, `ACCESS_NETWORK_STATE`, `WAKE_LOCK` (Q2: the audio system holds a wake lock while a track plays), `POST_NOTIFICATIONS` (media session notifications are exempt: [notification permission](https://developer.android.com/develop/ui/views/notifications/notification-permission)), `RECEIVE_BOOT_COMPLETED`, `BLUETOOTH_CONNECT` (device names and addresses are never read), `READ_PHONE_STATE`, `MODIFY_AUDIO_SETTINGS`. No `profileable`, no `debuggable`, no `usesCleartextTraffic`, no native code.

## Data Model and Interface Changes

### Core API used (change 1 blueprint)
`Mixer(profile)`, `setLevel(slot, level)`, `switchRoom(room)`, `setMuted(muted)`, `render(out, frames)`, read-only `activeBusCount`, `busesStarted`, `framesRendered`; `RoomId.PORCH_STANDIN`. Every `Mixer` call happens on the render thread: construction at the start of each loop, every setter, `render`, the counters, and chirp scheduling in any later change. The loop builds the `Mixer` before it creates the `AudioTrack` and calls `play()`, so the `Mixer` is complete before the first block is due. Building it takes longer than one 10 ms block (change 1's oracle: about 16 ms of CPU on a busy Mac, 30 ms cold), and it throws `IllegalArgumentException` for rates other than 48 000 Hz. It is never built between two blocks, and a build that throws ends the loop with `loop_ended` `start_failed` before any track exists (`RenderSessionTest.mixerIsBuiltBeforeTheTrackAndAFailedBuildEndsAsStartFailed`). Other threads never touch the `Mixer`; they send commands through the command ring, which the render thread drains and applies between blocks. No chirp is scheduled in this change; a later change that adds chirps sends them as commands through the same ring.

### Declared audio values (`ProbeAudioConfig`)
Probe values, not product values.

| Value | Setting |
|---|---|
| Format | 48 000 Hz, mono, `ENCODING_PCM_FLOAT`, streaming `AudioTrack` |
| Block | 480 frames (from `ProbeProfile`), `WRITE_BLOCKING` |
| Buffer | `max(getMinBufferSize(48 000, MONO, FLOAT), 9 600 × 4)` bytes; [`getMinBufferSize`](https://developer.android.com/reference/android/media/AudioTrack) returns bytes and a mono float frame is 4 bytes; a negative minimum refuses to start; the real `getBufferSizeInFrames()` is logged in `track` (N5) |
| Attributes | `USAGE_MEDIA`, `CONTENT_TYPE_MUSIC`; performance mode not set |
| Thread | `THREAD_PRIORITY_AUDIO` |
| Command ring | 256 records of 5 longs: opcode, argument a, argument b, intent ID, received time |
| Render event ring | 4 096 records of 10 longs: kind, time, 8 values |
| Sample intervals (logger thread, elapsed time) | Underruns and state 1 s; `getTimestamp` 10 s, as Google advises 10 s to 60 s once stable (N6); device at run start and every 60 s. Render stats every 48 000 rendered frames (render thread) |
| Trial preset | Porch stand-in, bed on, levels [64, 38, 33, 12, 47] (the illustrative R vector of DATA_MODEL, Q1), not muted |

### Threads and sources
| Source | Writer | Kinds |
|---|---|---|
| Render ring (SPSC, 10 longs, rejects other kinds and a second producer) | Render thread | `command_applied`, `render_stats`, `write_short`, `track`, `loop_ended` |
| Main event queue (locked, bounded at 1 024, drop and count) | Main thread | `run_start`, `prev_exit`, `service`, `screen`, `power`, `route`, `play`, `stop`, `command_refused`, `play_refused_background` |
| Logger samples | Logger thread | `underrun_sample`, `state_sample`, `timestamp`, `device_sample`, `events_dropped` |

The logger reads `AudioTrack` getters (`getUnderrunCount`, `getTimestamp`, `getRoutedDevice`) through a volatile reference that the render thread clears before it releases the track; a read that fails is recorded as failed, never skipped.

### Status row (`content://${applicationId}.probe/status`)
One row: `state` (idle, playing, stopping, stopped), `run_id`, `pid`, `elapsed_ns` (`elapsedRealtimeNanos` at the query), `run_elapsed_ns`, `frames_rendered` (total in the run), `underruns`, `short_writes`, `fgs_type` (from `getForegroundServiceType`, API 29+; 0 when not in the foreground; -1 below API 29), `events_dropped`, `commands_refused`.

### Export (`content://${applicationId}.probe/run/<run id>`)
A run is one process lifetime: the engine starts it with a random 32-hex run ID when it first starts in a process (the provider's `onCreate` at the latest) and writes `files/probe-runs/<run id>.jsonl`. After each drain the logger writes the batch through an unbuffered stream, so a kill loses at most the last undrained second (B8). The provider serves only IDs that match 32 hex characters and name an existing file. The first line is the header `{"schema":"quietnook.probe.export/1","run_id":…,"shell":"native","engine":…,"source":…}`, the second the `device` record. Each later line is `{"k":<kind>,"t":<ns since run start>,…}`. Flags are 0 or 1.

| Kind | Fields |
|---|---|
| `device` | `manufacturer`, `model`, `release`, `sdk`, `build_id`, `security_patch` |
| `prev_exit` | `reason`, `status`, `importance` (API 30+; no timestamp, no description) |
| `service` | `state` (created, foreground, background, destroyed), `fgs_type` |
| `screen` | `on`, `locked` (`KeyguardManager.isKeyguardLocked`) |
| `power` | `connected` |
| `route` | `type` (`AudioDeviceInfo.getType()` only), on start and on each routing change |
| `play`, `stop` | `intent_id` |
| `command_applied` | `op`, `a`, `b`, `intent_id`, `t_received` |
| `command_refused` | `op`, `reason` (invalid, queue_full, not_visible, not_ended) |
| `play_refused_background` | none |
| `track` | `buffer_frames`, `sample_rate` |
| `render_stats` | `frames`, `cpu_ns`, `wall_ns`, `worst_block_ns`, `peak_mdb`, `rms_mdb`, `active_buses`, `buses_started` (8 values) |
| `write_short` | `requested`, `written` (negative is a write error) |
| `loop_ended` | `reason` (stopped, write_error, start_failed) |
| `underrun_sample` | `ok`, `count`, `delta` |
| `state_sample` | `foreground`, `fgs_type`, `locked`, `music_volume`, `route_type`, `playing` |
| `timestamp` | `ok`, `frame_position`, `ts_ns` (`AudioTimestamp.nanoTime`, which is `CLOCK_MONOTONIC`, minus `System.nanoTime()` at run start) |
| `device_sample` | `battery_pct`, `charge_uah`, `temp_dc`, `plugged`, `pss_kb`, `gc_count`, `gc_bytes` |
| `events_dropped` | `render`, `main` |

`foreground` comes from `ActivityManager.getRunningServices`, which still returns the caller's own services; `fgs_type` is -1 below API 29. Commands: actions `quietnook.probe.action.PLAY` and `quietnook.probe.action.STOP`, optional long extra `intent_id`.

### Player state Media3 needs (N8)
Media3 1.11.2 shows the media notification and enters the foreground only when the player's timeline is not empty, `playWhenReady` is true and the state is `STATE_READY` or `STATE_BUFFERING` (`MediaNotificationManager.java:293-295`, `:377-379` at tag 1.11.2). `ProbePlayer` therefore holds one `MediaItem` (`mediaId` `probe`, title from the strings), reports `STATE_READY` with `playWhenReady` true while playing, and `STATE_IDLE` with `playWhenReady` false after Stop. The service calls `setForegroundServiceTimeoutMs(0)` in `onCreate`: the default `DEFAULT_FOREGROUND_SERVICE_TIMEOUT_MS = 600_000` would keep a stopped player in the foreground for up to 10 minutes. It also calls `setShowNotificationForIdlePlayer(SHOW_NOTIFICATION_FOR_IDLE_PLAYER_NEVER)`: by default Media3 1.11.2 keeps the notification of a stopped player, and its Play action would start the service in the foreground while no Activity is visible, where the engine refuses Play and `startForeground` is never called.

## Errors and Edge Cases
- Play while no Activity is visible: refused before any service start, `play_refused_background`, status stays stopped. This avoids `ForegroundServiceStartNotAllowedException` (API 31+) and meets the Android 17 rule that audio needs a visible Activity or a foreground service.
- Play while a loop is stopping: refused, `command_refused` `not_ended`.
- Stop: the main thread sets the stop flag and calls `pause()`, which returns a blocked write ([`write`](https://developer.android.com/reference/android/media/AudioTrack): a write may return a short count when another thread calls `pause`). The render thread leaves its loop, releases the track in `finally`, records `loop_ended` and posts "ended". The main thread never joins.
- Command ring full: `offer` returns false, `command_refused` `queue_full`; never waits. A new ring per Play, so nothing queued while stopped is replayed.
- A second producer or consumer thread on the command ring, a second producer or a main-thread kind on the render ring: `IllegalStateException`.
- Short write: counted, logged, remainder written before the next block. Negative write: `write_short` with the value, `loop_ended` `write_error`, the player goes idle and the screen shows the error; no retry in this change. A blocking write returns 0 only after `pause()`; three writes of 0 in a row without Stop are each logged as `write_short` and end the loop the same way, instead of spinning at audio priority.
- A failure after the track is created and before the loop runs (for example a getter of a track that died): the render thread releases the track itself, records `loop_ended` `start_failed` and posts "ended"; an `Error` is rethrown after the release.
- Frame and short-write totals: the counts of ended loops and the live loop are one immutable value, replaced in one volatile write when a loop starts and in "ended", so a status read never counts the last loop twice.
- Render ring full: record dropped, counted in `events_dropped`.
- A getter on a released or failing track: recorded with `ok` 0.
- Logger file write fails: logcat line with the probe tag; playback continues.
- Process killed: the run file holds everything drained up to the last second; the provider reads it from a new process by run ID.
- Previous exit reason below API 30: not recorded; survival is read from run ID, PID and per-second samples.
- Notification permission denied: the media notification is exempt.
- Known: the render loop starts before the session service is in the foreground. Play starts the service with `startService` and then the loop; Media3 calls `startForeground` once the player reports playing, which is asynchronous. On the AVD (2026-12-30) the loop ran 0.22 s, 0.42 s and at most 0.47 s before the `service` record said foreground (the record comes from a 1 s poll, so these are upper bounds). This is allowed because Play is accepted only while an Activity is visible: the app is in the foreground then, so audio and the service start are permitted, and the service is in the foreground before the Activity can leave. The code is left as it is.

## Testing
JVM tests in `probe/engine/src/test/kotlin/quietnook/probe/engine/`, run by `cd probe && ./gradlew :engine:testDebugUnitTest` on JDK 17 with `-XX:-DoEscapeAnalysis` and `-XX:TieredStopAtLevel=1` on the test JVM and no `isReturnDefaultValues`. Both flags follow change 1's test JVM, where C2 compilation gave false allocation counts. They cover pure Kotlin classes; `AudioTrackSink`, the service and the provider are checked on the emulator and in the rehearsal. The tester runs them on an arm64 Mac, where missing memory barriers show more often than on CI's x86 runner (N4).

| File | Tests |
|---|---|
| `CommandQueueTest.kt` | `twoThreadsDeliverEveryCommandOnceInOrder` (1 000 000 commands, producer retries refused offers, consumer must receive exactly 1 000 000, timeout 60 s), `twoThreadsWithSlowProducer`, `twoThreadsWithSlowConsumer`, `fullQueueRefusesWithoutBlocking`, `secondProducerThreadIsRefused`, `secondConsumerThreadIsRefused`, `drainAllocatesNothing` |
| `CommandValidationTest.kt` | `invalidLevelSlotOrRoomNeverReachesQueue` |
| `RenderLoopTest.kt` | `commandsApplyOnlyBetweenBlocks` (the command is offered from inside the fake mixer's `render`; in every `RenderLoopTest` the fake `MixTarget` asserts on each call that `Thread.currentThread()` is the render thread the test started, so a `Mixer` call from another thread fails the test), `shortWriteIsCountedAndCompleted` (the loop's `framesWritten` equals the frames the sink accepted), `zeroWritesWithoutStopEndTheLoopAsWriteError`, `zeroWritesBetweenProgressAreRetried`, `writeErrorEndsTheLoopAndIsRecorded`, `steadyStateLoopAllocatesNothing` (10 s with the real core `Mixer`; first asserts that the test JVM runs with both `-XX:-DoEscapeAnalysis` and `-XX:TieredStopAtLevel=1`) |
| `RenderSessionTest.kt` | `stopThenPlayKeepsOneLiveLoopAndOneRelease` (a sink that blocks in `write` until `pause`; inside each `release()` the session's live sink reference is already cleared), `playIsRefusedUntilEnded`, `mixerIsBuiltBeforeTheTrackAndAFailedBuildEndsAsStartFailed`, `framesWrittenCountsEveryLoopOnce` (two loops, the live one and each ended one counted once), `aThrowAfterTheTrackIsCreatedReleasesIt` |
| `PeriodicSamplerTest.kt` | `underrunDeltaIsRecordedEverySecondOfElapsedTime`, `samplesContinueWhileRenderStalls`, `timestampEveryTenSecondsCountsFailedReads` |
| `EventRingTest.kt` | `fullRingDropsAndCountsWithoutBlocking`, `recordsArriveInOrderAcrossThreads`, `everyRenderKindRoundTripsAllFields`, `secondProducerThreadIsRefused`, `mainThreadEventsNeverEnterTheRenderRing` |
| `ExportSchemaTest.kt` | `fieldOutsideAllowlistIsRefused`, `deviceHeaderHoldsOnlyAllowlistedFields`, `simulatedRunExportHasNoPersonalDataPatterns`, `timesAreOffsetsFromRunStart`, `invalidRunIdsAreRefused` |
| `AudioConfigTest.kt` | `declaredAudioValuesMatchBlueprint` |

The tester also makes seven small breaks, each alone in a scratch copy of the head under `.orpus/reports/mutants/<head12>`, and sees the named test fail (criterion `named-tests-catch-breaks`): the command ring's index published before the record fields, commands applied in the middle of a block, the rest of a short write dropped, an unknown export field accepted, an allocation in the block path (`steadyStateLoopAllocatesNothing`), Play allowed to start a second loop while the first is stopping (`stopThenPlayKeepsOneLiveLoopAndOneRelease`), and, in a copy of the trial reader, three reader breaks (every row Pass, no run ID cross-check, no zero-sample rule), each of which must make `trial_read_test.py` exit non-zero. The provider's refusal of invalid run IDs is checked on the emulator by `emu-play-stop-lock-kill`. Emulator, on the dedicated probe AVD with the APK built for the head: Play, Stop, Play; power off and screen off for 60 s; kill without Stop and read the log; Play refused in the background. Phone: the early device check in [trial.md](../../../probe/trial/trial.md), outside the merge criteria, rehearsed on the AVD first.

## APK on the tester's machine only (Owner decision, 2026-12-30)

The repository is public, so the Owner allows no APK on GitHub in any form, neither a workflow artifact nor a release. The AAR and the core JAR are not uploaded either. CI builds and checks them and prints their SHA-256 in the job log, nothing more.

The tester builds the APK once per head that needs the emulator or the phone, with criterion `apk-builds-for-head`:
1. The checkout of the head has no change to a tracked file (`git status --porcelain -uno` prints nothing).
2. `cd probe && ./gradlew --no-daemon -q :engine:assembleRelease :app:assembleRelease -Pprobe.sourceRevision=<head sha>`.
3. The checkout still has no change to a tracked file, and the APK's version name is `m0-` plus the first 12 characters of the head SHA.
4. After the APK checks pass, the APK is copied to `qn-probe-<head sha>/probe.apk` in the temp folder (`$TMPDIR`, else `/tmp`), outside the repository, and its SHA-256 is written beside it in `probe.apk.sha256` and printed for the evaluation. That folder is the one write outside `.orpus/reports/` the contract allows; the evaluation does not remove it and records its path and SHA-256.
5. Right after the evaluation passes, the lead copies both files to a lasting folder outside the repository and runs `shasum -a 256 -c probe.apk.sha256` there, because macOS may clean the temp folder before the phone is available. If both copies are lost, a new build of the same head is a new file and needs a new evaluation of the APK criteria before the phone uses it (trial.md, section 1).

Every other APK criterion (`apk-manifest-exact`, `emu-play-stop-lock-kill`, `emu-play-refused-in-background`), the AVD rehearsal and the phone read that one file. Each refuses it unless it lies in the folder named after the head being evaluated, still matches its recorded SHA-256, and carries the version name of that head. A file rebuilt later, replaced, or built for another head is refused. The phone install compares the SHA-256 with the value in the evaluation before `adb install` (trial.md, sections 1 and 3.3).

The tester's APK is not the same file as the APK CI builds: each machine signs with its own debug key and the build is not shown to be reproducible, so no criterion compares their hashes.

## CI workflow layout
`.github/workflows/probe-android.yml`, read by criterion `ci-workflow-shape`. Trigger `pull_request` with `paths` `probe/**` and `.github/workflows/probe-android.yml`, with `on:` written as a map (`on:` on its own line, `pull_request:` under it); no `push`, no `pull_request_target`. Steps have no `name:` keys: each starts with `- uses:` or `- run:`. The Gradle line filters and excludes no test (no `-x`, `--tests`, `-Dtest` or `--exclude-task`). `permissions: contents: read`, nothing else. Job key `probe-android:` at two spaces, `runs-on: ubuntu-latest`, `timeout-minutes: 45`. No `if:`, no `continue-on-error:`, no `shell:`, no `|| true`, no `|| :`, no `set +e`, no `secrets.`, and no publishing step of any kind: no upload, release, `gh` command, deploy, pages, `curl`, `wget` or push, and no write permission. Exactly three `uses:` steps and three `run:` steps, in this order:
1. `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` with `ref: ${{ github.event.pull_request.head.sha }}` and `persist-credentials: false`.
2. `gradle/actions/wrapper-validation@e8fca55a592a1b6a1217db26eec54c8faaf5aceb`.
3. `actions/setup-java@d1374f8ac74474200d16ef8ecee22c7ae7a51880` with `distribution: temurin`, `java-version: '17'`.
4. `run: cd probe && ./gradlew --no-daemon :core:test :engine:testDebugUnitTest :engine:assembleRelease :app:assembleRelease -Pprobe.sourceRevision="$HEAD_SHA"`, with `HEAD_SHA` set from the head SHA in `env:`. The image already has platform 37.0 and build tools 37.0.0 (Q13 closed).
5. `run: python3 -I probe/scripts/check_apk_manifest.py probe/app/build/outputs/apk/release/app-release.apk`.
6. `run: sha256sum probe/app/build/outputs/apk/release/app-release.apk probe/engine/build/outputs/aar/engine-release.aar`.

Signing: the release build type uses `signingConfigs.getByName("debug")`. AGP creates the debug keystore on the machine that builds; it is never committed, cached, uploaded or read from a secret.

## Implementation Phases

### Phase 1: Toolchain
**Tasks**:
- [ ] 1.1 Root build, settings, catalog, properties, `.gitignore`, engine and app build files, lockfiles, verification metadata with both aapt2 jars and `verify-metadata` true

**Completion Criteria**: `versions-pinned`, `lock-and-verification-refuse-drift` pass; `:app:assembleRelease` builds; the merged manifest matches the Manifest tables. If the build does not configure, R8 runs out of memory, the Kotlin library is not 2.2.x or the merged manifest differs, stop and report to the lead.

### Phase 2: Pure Kotlin engine parts
**Tasks**:
- [ ] 2.1 `ProbeAudioConfig` · Test: `AudioConfigTest.kt`
- [ ] 2.2 Commands, ring, validator · Test: `CommandQueueTest.kt`, `CommandValidationTest.kt`
- [ ] 2.3 Render event ring, main event queue · Test: `EventRingTest.kt`
- [ ] 2.4 Render loop, mixer port, render session · Test: `RenderLoopTest.kt`, `RenderSessionTest.kt`
- [ ] 2.5 Periodic sampler · Test: `PeriodicSamplerTest.kt`
- [ ] 2.6 Export schema, writer, run IDs · Test: `ExportSchemaTest.kt`

**Completion Criteria**: `engine-jvm-tests-pass` on an arm64 Mac.

### Phase 3: Android engine
**Tasks**:
- [ ] 3.1 `AudioTrackSink`, `RenderThread`, `CoreMixTarget`
- [ ] 3.2 Logger thread, Android probes, exit reasons
- [ ] 3.3 Player, session service, controller, visibility, receiver, provider, engine manifest

**Completion Criteria**: release AAR builds; `no-network-code` passes.

### Phase 4: Activity
**Tasks**:
- [ ] 4.1 Activity, strings, data extraction rules, app manifest

**Completion Criteria**: `strings-bilingual`, `apk-builds-for-head`, `apk-manifest-exact`.

### Phase 5: CI
**Tasks**:
- [ ] 5.1 Workflow and `probe/scripts/check_apk_manifest.py`

**Completion Criteria**: `ci-workflow-shape`; job green on the PR head with both SHA-256 values in its log.

### Phase 6: Emulator, trial, docs
**Tasks**:
- [ ] 6.1 Emulator criteria on the probe AVD
- [ ] 6.2 `trial_read.py`, `trial_read_test.py` and the rehearsal of trial.md on the AVD
- [ ] 6.3 Probe-only commands in `.dev/project.md` and the process contract; privacy and media checks
- [ ] 6.4 Plan section 2 update, after change 1 merges

**Completion Criteria**: `emu-play-stop-lock-kill`, `emu-play-refused-in-background`, `trial-reader-cases`, `trial-rehearsed-on-avd`, `no-media-or-personal-data`, `process-gates`.

## Risks and Mitigations
| Risk | Mitigation |
|------|------------|
| Change 1's `Mixer` API moves | Use only change 1's blueprint API, behind `MixTarget`; the criteria require change 1 on main |
| Editing change 1's settings and catalog makes change 1's `no-android-dependency` check fail here | That check belongs to change 1's contract (lead decision, 2026-12-30); this contract checks that `probe/core` is unchanged and free of Android |
| The unexported service breaks Media3 | The emulator criteria play, stop and play through it; if they fail, a new rev exports it with the one action (Q3) |
| Android 17 silences the app without an exception | The trial fails on an `AudioHardening` entry, on missing frames, or when the Owner does not hear it after the run |
| Underruns or a killed process when locked | That is the trial's question; the plan's stop rule applies |
| A phone that wakes on unplug voids every run | The Owner unplugs first, waits 5 s and checks that the screen is on, then presses power (the last screen-off counts); a 2-minute unplug check before the run |
| Commands missing on an older phone | Every command in trial.md has an on-screen fallback |
| A personal phone's logs or settings are exposed or left changed | Only the probe's own log lines are collected; every changed setting is recorded and restored, Do Not Disturb to its recorded mode; files stay outside the repository |
| R8 exceeds the 1 GB heap | Stop and report; R8 stays on |
| Criteria rejected by the reviewer hook | No `)` directly followed by `*`; every scratch file under `.orpus/reports/` (git-ignored, the tester's report path), removed at the end, except the one APK folder; every command run on a good fixture and on mutants under sh, bash and zsh |
| The temp folder loses the APK before the phone run | The lead copies it to a lasting folder right after the evaluation passes and checks its hash there and again before install; a lost file needs a new evaluation |
| The reader passes a run on thin or wrong evidence | Coverage counts, the run ID cross-check, values read from files rather than typed, and the reader's unit cases (`trial-reader-cases`) |

## Open Questions
See [proposal](proposal.md), Open Questions.
