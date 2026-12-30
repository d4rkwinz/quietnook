# Tasks: probe-audio-service

## Progress: [0/14]

## 1. Toolchain

- [ ] 1.1 Add the Android modules to the `probe/` root. If the build does not configure on these versions, stop and report to the lead; do not change versions.
  - `probe/build.gradle.kts`: Kotlin JVM, AGP library, AGP application and Compose compiler plugins, each `apply false`.
  - `probe/settings.gradle.kts`: `google()` in `pluginManagement` and `dependencyResolutionManagement`; `include(":engine", ":app")`. Regenerate `probe/settings-gradle.lockfile`.
  - `probe/gradle/libs.versions.toml`: `agp = "9.2.1"`, `media3 = "1.11.2"`, `compose-bom = "2026.09.00"`, `activity-compose = "1.13.1"`, plugin aliases for `com.android.library`, `com.android.application` and `org.jetbrains.kotlin.plugin.compose` (version ref `kotlin`).
  - `probe/gradle.properties`: `android.useAndroidX=true`. `probe/.gitignore`: `local.properties`.
  - `probe/engine/build.gradle.kts`: namespace `quietnook.probe.engine`, `compileSdk = 37`, `minSdk = 24`, `jvmToolchain(17)`, Java 17 compile options, `api(project(":core"))`, `media3-session` and `media3-common`, test dependency `kotlin("test")`, `testOptions { unitTests.all { it.jvmArgs("-XX:-DoEscapeAnalysis") } }`, `consumerProguardFiles("consumer-rules.pro")`, strict locking. No `ignoreFailures`, `isReturnDefaultValues`, test exclusion or disabled task.
  - `probe/app/build.gradle.kts`: namespace `quietnook.probe.app`, `applicationId = "quietnook.internal.probe.nativeshell"`, `compileSdk = 37`, `minSdk = 24`, `targetSdk = 36`, `versionCode = 1`, `versionName = "m0-" + ` the first 12 characters of Gradle property `probe.sourceRevision` (default `local`), `jvmToolchain(17)`, Compose on, `implementation(project(":engine"))`, the Compose BOM with `ui`, `foundation`, `material3`, and `activity-compose`. Release: `isMinifyEnabled = true`, `isShrinkResources = true`, not debuggable, `signingConfig = signingConfigs.getByName("debug")`. No signing config block, store file, alias or password. Strict locking.
  - Write the lockfiles, then `probe/gradle/verification-metadata.xml` with SHA-256 for every artifact (`--write-verification-metadata sha256`), and check that `<verify-checksums>true</verify-checksums>` is set.

  · Check: `cd probe && ./gradlew :core:test :engine:assembleRelease :app:assembleRelease` builds. Criteria `versions-pinned`, `release-signing-debug-only` and `lock-and-verification-refuse-drift` pass. Confirm and record in the commit: the resolved Kotlin standard library (2.2.x expected), the exact lock state error text for media3-session, and the verification error text. If either text differs from the criterion, stop and report to the lead.

## 2. Pure Kotlin engine parts

Every test file starts with a header comment, in its first 20 lines, saying the results are engineering evidence only and do not count for QN-01, QN-02 or an M0 threshold. All tests are in package `quietnook.probe.engine` under `probe/engine/src/test/kotlin/quietnook/probe/engine/`.

- [ ] 2.1 Add `ProbeAudioConfig.kt` with the declared audio values of the blueprint and the trial preset. · Test: `AudioConfigTest.kt` (`declaredAudioValuesMatchBlueprint`)
- [ ] 2.2 Add `command/Command.kt` (opcodes), `command/CommandQueue.kt` (SPSC ring of 256 records of 5 longs in one preallocated `LongArray`, `AtomicLong` head and tail with ordered writes, `offer` returns false when full and counts it, the first producer thread is recorded and any other throws `IllegalStateException`, `drain(sink, max)` calls the sink per record without allocating) and `command/CommandValidator.kt` (level 0 to 100, slot 0 to 4, room porch or cafe, checked before `offer`). · Test: `CommandQueueTest.kt` (`twoThreadsDeliverEveryCommandOnceInOrder` with 1 000 000 commands and a 60 s timeout, `fullQueueRefusesWithoutBlocking`, `secondProducerThreadIsRefused`, `drainAllocatesNothing`), `CommandValidationTest.kt` (`invalidLevelSlotOrRoomNeverReachesQueue`)
- [ ] 2.3 Add `instrument/EventKind.kt` and `instrument/EventRing.kt` (SPSC ring of 4 096 records of 4 longs, drop and count when full, never wait). · Test: `EventRingTest.kt` (`fullRingDropsAndCountsWithoutBlocking`, `recordsArriveInOrderAcrossThreads`)
- [ ] 2.4 Add `render/AudioSink.kt` (`write(buf, off, frames): Int`, `underrunCount()`, `timestamp(out)`), `render/MixTarget.kt` (the core `Mixer` calls this change uses) and `render/RenderLoop.kt`: per block drain the queue and apply to the target, render 480 frames, write with retry of short writes, track peak, sum of squares, worst block time and thread CPU through an injected clock, and every 48 000 frames record `underrun_sample` and `render_stats`, every 240 000 frames `timestamp`. · Test: `RenderLoopTest.kt` (`commandsApplyOnlyBetweenBlocks` with a fake sink that offers a command from inside `write`, `shortWriteIsCountedAndCompleted`, `underrunDeltaIsRecordedEverySecond` with fake counts 0, 0, 3, `steadyStateLoopAllocatesNothing` with the real core `Mixer` behind `MixTarget`, which first asserts the escape-analysis flag)
- [ ] 2.5 Add `export/ExportSchema.kt` (schema `quietnook.probe.export/1`, the kinds and fields of the blueprint table), `export/ExportWriter.kt` (JSON lines, header first, refuses any other kind or field, times as offsets from run start) and `export/DeviceHeader.kt` (the six allowlisted device fields from a provided map). · Test: `ExportSchemaTest.kt` (`fieldOutsideAllowlistIsRefused`, `deviceHeaderHoldsOnlyAllowlistedFields`, `simulatedRunExportHasNoPersonalDataPatterns`, `timesAreOffsetsFromRunStart`). Build any planted path, email or address string by concatenation, so no literal personal-data pattern appears in the diff.

## 3. Android engine

- [ ] 3.1 Add `render/AudioTrackSink.kt` (the blueprint's format, attributes and buffer; `getUnderrunCount`, `getTimestamp`), `render/CoreMixTarget.kt` and `render/RenderThread.kt` (`THREAD_PRIORITY_AUDIO`, start, stop flag and join with a 2 s timeout, release of the track). · Check: `:engine:assembleRelease`; behaviour on the emulator in 6.1.
- [ ] 3.2 Add `instrument/LoggerThread.kt` (drains the event ring every 1 s and on lifecycle events into `files/probe-runs/<run id>.jsonl` through `ExportWriter`; a run ID of 32 random hex characters per process start), `instrument/DeviceSampler.kt` (sticky battery intent, `BatteryManager` charge counter, `Debug.getPss`, `Debug.getRuntimeStat` GC count and bytes, every 60 s) and `instrument/ExitReasons.kt` (`getHistoricalProcessExitReasons` on API 30+, reason, status and importance only). · Check: `:engine:assembleRelease`; records on the emulator in 6.1.
- [ ] 3.3 Add `session/ProbePlayer.kt` (`SimpleBasePlayer`: play starts the render thread, stop and pause stop it), `session/ProbeSessionService.kt` (`MediaSessionService`; logs `service` records with `getForegroundServiceType` on API 29+; screen and power receivers registered not exported), `session/Visibility.kt` (started-Activity counter the shell reports), `session/ProbeController.kt` (main thread; validates, enqueues, refuses Play with `play_refused_background` when no Activity is visible, sends the trial preset before Play), `command/ProbeCommandReceiver.kt` (the five actions, extras and optional `intent_id`), `export/ProbeExportProvider.kt` (status row of the blueprint; `run/<id>` served read-only for IDs matching 32 hex characters, after a logger flush; insert, update and delete unsupported) and `probe/engine/src/main/AndroidManifest.xml` exactly as the blueprint's manifest table. · Check: `no-network-code`; the emulator criteria in 6.1.

## 4. Activity

- [ ] 4.1 Add `probe/app/src/main/AndroidManifest.xml` (Activity, application flags, the two `tools:node="remove"` entries), `ProbeActivity.kt` (reports visibility in `onStart` and `onStop`, connects a `MediaController`), `ProbeScreen.kt` (Play, Stop, stand-in switch, five sliders, mute, status text polled once a second while visible, no animation), `res/values/strings.xml` and `res/values-vi/strings.xml` with the same keys (`app_name` "QuietNook probe" and "QuietNook thử nghiệm"), and `res/xml/data_extraction_rules.xml` excluding everything from cloud backup and device transfer. · Check: `strings-bilingual`; `apk-manifest-exact` run against a local release APK; record the form in which `apkanalyzer` prints `foregroundServiceType`.

## 5. CI

- [ ] 5.1 Add `.github/workflows/probe-android.yml` in the blueprint's "CI workflow layout". The manifest step runs the same Python check as `apk-manifest-exact`. The workflow must not contain the words `secrets.`, `keystore` or `signing`, even in comments. · Check: `ci-workflow-shape`; the job is green on the PR head; `apk-artifact-for-head` and `apk-manifest-exact` pass against its artifact. If the runner has no `sdkmanager` or no accepted licences, stop and report to the lead.

## 6. Emulator, trial document, docs

- [ ] 6.1 On a dedicated probe AVD (`trial.md`, section 2), run `emu-play-locked-smoke` and `emu-play-refused-in-background` against the CI artifact of the head. · Check: both print their OK line.
- [ ] 6.2 Complete `trial.md` with what 6.1 showed: the exact status row form, the `dumpsys` lines used, and any command that differs on the emulator. Do not run it on the phone. · Check: `trial-procedure-followable`.
- [ ] 6.3 Add `cd probe && ./gradlew :engine:testDebugUnitTest :engine:assembleRelease :app:assembleRelease` to Build Commands in `.dev/project.md` and as a gate in `.orpus/protocol/process-contract.md` (owner-review by its own text), labelled probe-only on the same line; it needs JDK 17 and the Android SDK (platform 37.0, build tools 37.0.0); the product stack stays undecided. Then run `no-media-files`, `no-personal-data`, `core-stays-jvm-and-untouched`, `node .github/scripts/check-links.cjs` and the spec validation. · Check: `probe-android-command-documented` and the four checks exit 0.

---

## Notes

- 16 engine tests in 6 files; criterion `engine-jvm-tests-pass` names each one and needs at least 16 testcases.
- JVM, CI and emulator results and the early device check are engineering evidence only. They never count for QN-01, QN-02 or an M0 threshold, and the early check's numbers are never reported for either candidate.
- The tester needs JDK 17, the Android SDK (cmdline-tools with `apkanalyzer`, platform 37.0, build tools 37.0.0 with `aapt2` and `apksigner`, emulator and the API 37.0 Google APIs arm64 image), `ANDROID_HOME` set and `gh` signed in. The APK comes from CI; the tester does not build it.
- Comments are read by the criteria: `probe/engine/build.gradle.kts` may not mention `ignoreFailures`, `excludeTestsMatching`, `isReturnDefaultValues` or `enabled = false` even in a comment; the `jvmArgs("-XX:-DoEscapeAnalysis")` call stays on one line.
- The acceptance criteria are in [criteria.json](criteria.json); the trial procedure is in [trial.md](trial.md).
